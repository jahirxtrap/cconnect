<script lang="ts">
  import { FitAddon } from "@xterm/addon-fit";
  import { SearchAddon } from "@xterm/addon-search";
  import { UnicodeGraphemesAddon } from "@xterm/addon-unicode-graphemes";
  import { WebLinksAddon } from "@xterm/addon-web-links";
  import { WebglAddon } from "@xterm/addon-webgl";
  import { Terminal } from "@xterm/xterm";
  import { untrack } from "svelte";
  import { escapeCloses } from "$lib/app/escapeCloses";
  import { localPreview, openFilePreview, openSharedLink, sharedLinkActions } from "$lib/app/filePreview";
  import type { PreviewRequest } from "$lib/app/navigation.svelte";
  import { openAside } from "$lib/app/openViewing";
  import { decodeBase64 } from "$lib/data/base64";
  import { linkedFileName } from "$lib/data/format";
  import { fileNameOf } from "$lib/data/paths";
  import { isInstallLink } from "$lib/data/installRequest";
  import { clipboardFiles } from "$lib/data/pastedFile";
  import type { TerminalConnector, TerminalLink, TerminalStatus } from "$lib/data/terminalLink";
  import { suggestionOfLink, type SuggestionItem } from "$lib/markdown/cconnectBlock";
  import { isDesktop, isTouch } from "$lib/platform";
  import type { LocalFile } from "$lib/platform/deviceFile";
  import { copyText, pasteText } from "$lib/platform/clipboard";
  import { clipboardImages, type SharedContent } from "$lib/platform/pastedContent";
  import ContextMenu from "$lib/ui/ContextMenu.svelte";
  import DropOverlay from "$lib/ui/DropOverlay.svelte";
  import ExternalLinkDialog from "$lib/ui/ExternalLinkDialog.svelte";
  import FileActionsPopup from "$lib/ui/FileActionsPopup.svelte";
  import { fileDrop } from "$lib/ui/fileDrop";
  import LinkMenuItems from "$lib/ui/LinkMenuItems.svelte";
  import { menuPointOf, type MenuPoint } from "$lib/ui/menuSurface";
  import { nativeScrollbarWidth } from "$lib/ui/scrollbar";
  import { openWebLink } from "$lib/ui/webLink";
  import { clicksAside, defaultKeys, MAIN_BUTTON, shortcuts, signature } from "$lib/platform/shortcuts.svelte";
  import { installOffers } from "$lib/screens/install/installOffers.svelte";
  import { backend, type Profile } from "$lib/services/backend.svelte";
  import { chatTerminalImage, type PtyInfo } from "$lib/services/terminalApi";
  import { theme } from "$lib/design/theme.svelte";
  import { keepDeviceSized } from "./deviceCanvas";
  import { sharedLinkProvider } from "./sharedLinks";
  import TerminalFind from "./TerminalFind.svelte";
  import { FONT_SIZE, fontReady, LINE_HEIGHT, terminalContrast, terminalFont, terminalTheme } from "./theme";
  import "@xterm/xterm/css/xterm.css";

  interface Props {
    connect: TerminalConnector;
    autofocus?: boolean;
    appShortcuts?: string[];
    pty?: PtyInfo | null;
    upload?: ((file: LocalFile) => Promise<string | null>) | null;
    server?: Profile | null;
    onStatus?: (status: TerminalStatus) => void;
    onTitle?: (title: string) => void;
  }

  const {
    connect,
    autofocus = true,
    appShortcuts = [],
    pty = null,
    upload = null,
    server = null,
    onStatus,
    onTitle,
  }: Props = $props();

  const ptyBackend = $derived(pty?.backend ?? null);
  const ptyBuild = $derived(pty?.build ?? null);
  const windowsPty = $derived(
    ptyBackend && ptyBackend !== "pty"
      ? { backend: ptyBackend, ...(ptyBuild === null ? {} : { buildNumber: ptyBuild }) }
      : null,
  );

  const SCROLLBACK = 5000;
  const FIT_SETTLE_MS = 250;
  const GLIDE_DECAY_MS = 325;
  const GLIDE_GRACE_MS = 80;
  const GLIDE_FLOOR = 0.04;
  const FRAME_CAP_MS = 32;
  const SPEED_WEIGHT = 0.6;
  const FOCUS_MODE = 1004;
  const FOCUS_REPORTS = new Set(["\x1b[I", "\x1b[O"]);
  const WEB_SCHEMES = new Set(["http:", "https:"]);
  const FILE_SCHEME = "file:";
  const RIGHT_BUTTON = 2;
  const NATIVE_PASTE = defaultKeys("edit.paste");
  const XTERM_GUTTER = 14;
  const CONTROL_CHARS = /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/g;
  const CLIPBOARD_OSC = 52;
  const CLIPBOARD_SELECTION = "c";
  const CLIPBOARD_QUERY = "?";
  const CLIPBOARD_LIMIT = 1 << 20;

  let host = $state<HTMLDivElement | null>(null);
  let terminal: Terminal | null = null;
  let relayout: (() => void) | null = null;
  let link: TerminalLink | null = null;
  let reduced = false;
  let pendingFocus = false;
  let takesPaste = $state(false);
  let finder = $state.raw<SearchAddon | null>(null);
  let finding = $state(false);
  let findRequest = $state(0);
  let rail = $state<HTMLDivElement | null>(null);
  let railSpan = $state<HTMLDivElement | null>(null);
  let followRail: (() => void) | null = null;
  const railWidth = isTouch ? 0 : nativeScrollbarWidth() || XTERM_GUTTER;

  const encoder = new TextEncoder();
  const decoder = new TextDecoder();

  const focused = () => document.hasFocus() && !!host?.contains(document.activeElement);

  const writeClipboard = (data: string) => {
    const [selection, payload] = data.split(";");
    if (payload === undefined || payload === CLIPBOARD_QUERY || (selection && !selection.includes(CLIPBOARD_SELECTION))) {
      return true;
    }
    if (payload.length > CLIPBOARD_LIMIT || !focused()) return true;
    let text = "";
    try {
      text = decoder.decode(decodeBase64(payload));
    } catch {
      return true;
    }
    if (text) void copyText(text);
    return true;
  };

  const copySelection = (term: Terminal) => {
    const selected = term.getSelection();
    if (!selected) return false;
    void copyText(selected);
    term.clearSelection();
    return true;
  };

  const sharedPreview = (uri: string): PreviewRequest | null => {
    const scheme = server ? backend.schemeOf(server) : "";
    if (!server || !scheme || !uri.startsWith(`${scheme}/`)) return null;
    const url = backend.resolveShared(uri, server);
    return { url, name: linkedFileName(url), onDelete: null };
  };

  const cliImage = async (uri: string, profile: Profile): Promise<PreviewRequest | null> => {
    const image = await chatTerminalImage(profile, uri);
    return image ? localPreview(image, fileNameOf(new URL(uri).pathname)) : null;
  };

  const openCliImage = async (uri: string, profile: Profile, aside: boolean) => {
    const image = await cliImage(uri, profile);
    if (image) openFilePreview(image, aside ? "beside" : null);
  };

  const webLinkOf = (uri: string) => {
    const target = URL.parse(uri);
    return target && WEB_SCHEMES.has(target.protocol) ? target.href : null;
  };

  const opensOutside = (uri: string) => isInstallLink(uri) || webLinkOf(uri) !== null;

  const showLinkMenu = async (uri: string, at: MenuPoint | null) => {
    const shared = sharedPreview(uri) ?? (server && uri.startsWith(FILE_SCHEME) ? await cliImage(uri, server) : null);
    if (shared) linkMenu = { shared, at };
    else if (at && opensOutside(uri)) outsideMenu?.show(at, uri);
    else return false;
    return true;
  };

  const takeSuggestion = ({ text, mode }: SuggestionItem) => {
    link?.suggest?.(mode === "draft" ? `${text} ` : text);
    terminal?.focus();
  };

  const openLink = (uri: string, at: MenuPoint | null, aside = false) => {
    const shared = sharedPreview(uri);
    const suggestion = suggestionOfLink(uri);
    if (suggestion) takeSuggestion(suggestion);
    else if (isInstallLink(uri)) installOffers.offerLink(uri);
    else if (shared) openSharedLink(shared, () => (linkMenu = { shared, at }));
    else if (server && uri.startsWith(FILE_SCHEME)) void openCliImage(uri, server, aside);
    else {
      const web = webLinkOf(uri);
      if (web) openWebLink(web, aside, (link) => (externalLink = link));
    }
  };

  let externalLink = $state<string | null>(null);

  let pointedLink: string | null = null;
  let hoveredLink: string | null = null;
  let pressedLink: string | null = null;
  let linkMenu = $state<{ shared: PreviewRequest; at: MenuPoint | null } | null>(null);
  let outsideMenu = $state<ContextMenu<string> | null>(null);

  const activateLink = (event: MouseEvent, uri: string) => {
    if (event.button === MAIN_BUTTON) openLink(uri, menuPointOf(event));
  };

  const hoverLink = (_event: MouseEvent, uri: string) => {
    pointedLink = uri;
    hoveredLink = sharedPreview(uri) || uri.startsWith(FILE_SCHEME) || opensOutside(uri) ? uri : null;
  };

  const leaveLink = () => {
    pointedLink = null;
    hoveredLink = null;
  };

  const takeLink = (event: MouseEvent, opens: "mousedown" | "mouseup", open: (uri: string) => void) => {
    const uri = pressedLink;
    if (uri === null || event.type === "mousemove") return;
    event.preventDefault();
    event.stopPropagation();
    if (event.type === "mouseup") pressedLink = null;
    if (event.type === opens) open(uri);
  };

  const pressLink = (event: MouseEvent) => {
    if (event.type === "mousedown") pressedLink = (isTouch ? event.button === MAIN_BUTTON : clicksAside(event)) ? pointedLink : null;
    if (isTouch) takeLink(event, "mousedown", (uri) => openLink(uri, menuPointOf(event)));
    else takeLink(event, "mouseup", (uri) => openAside(() => openLink(uri, menuPointOf(event), true)));
  };

  const quoted = (path: string) => (/\s/.test(path) ? `"${path}"` : path);

  const paste = (text: string) => terminal?.paste(text.replace(CONTROL_CHARS, ""));

  const mention = (paths: string[]) => paste(`${paths.map(quoted).join(" ")} `);

  const sendFiles = async (files: LocalFile[]) => {
    if (!upload || !files.length) return;
    const paths = (await Promise.all(files.map(upload))).filter((path): path is string => path !== null);
    if (paths.length) mention(paths);
  };

  const pasteClipboard = async () => {
    const text = await pasteText();
    if (text) paste(text);
    else await sendFiles(await clipboardImages());
  };

  const shortcutHandled = (term: Terminal, event: KeyboardEvent) => {
    const action = shortcuts.idFor(signature(event), "terminal");
    if (action === "terminal.find") {
      event.preventDefault();
      find();
      return true;
    }
    if (action === "edit.copy") return copySelection(term);
    if (action !== "edit.paste" || !isDesktop) return false;
    if (signature(event) === NATIVE_PASTE) return true;
    event.preventDefault();
    void pasteClipboard();
    return true;
  };

  const keepSelection = (event: MouseEvent) => {
    pressLink(event);
    if (isTouch) return;
    const selected = !!terminal?.hasSelection();
    const held = event.ctrlKey && pointedLink !== null;
    if (!selected && !hoveredLink && !held) return;
    const idle = event.type === "mousemove" && event.buttons === 0 && selected;
    if (idle || (event.type !== "mousemove" && (held || event.button === RIGHT_BUTTON))) event.stopPropagation();
  };

  const onContextMenu = (event: MouseEvent) => {
    const term = terminal;
    if (!term || isTouch) return;
    event.preventDefault();
    const otherwise = () => !copySelection(term) && term.modes.mouseTrackingMode === "none" && void pasteClipboard();
    if (hoveredLink && !term.hasSelection()) void showLinkMenu(hoveredLink, menuPointOf(event)).then((shown) => shown || otherwise());
    else otherwise();
  };

  const onPaste = (event: ClipboardEvent) => {
    if (!upload) return;
    const files = clipboardFiles(event.clipboardData);
    if (!files.length && event.clipboardData?.getData("text/plain")) return;
    event.preventDefault();
    event.stopPropagation();
    if (files.length) void sendFiles(files);
    else void clipboardImages().then(sendFiles);
  };

  export function focus() {
    pendingFocus = terminal === null;
    terminal?.focus();
    if (document.hasFocus()) link?.activate();
  }

  const claim = () => link?.activate();

  const takeOver = (event: PointerEvent) => {
    claim();
    if (!reduced) return;
    event.preventDefault();
    event.stopPropagation();
    if (!isTouch) terminal?.focus();
  };

  export function find() {
    finding = finder !== null;
    findRequest++;
  }

  const closeFind = () => {
    finding = false;
    terminal?.focus();
  };

  export function toggleKeyboard() {
    if (document.activeElement?.classList.contains("xterm-helper-textarea")) terminal?.blur();
    else terminal?.focus();
  }

  export function sendKey(bytes: number[]) {
    claim();
    link?.send(new Uint8Array(bytes));
    terminal?.focus();
  }

  export const receives = () => takesPaste && upload !== null;

  export function receive({ files, text }: SharedContent) {
    if (text) paste(text);
    void sendFiles(files);
  }

  export function disconnect() {
    link?.close();
  }

  $effect(() => {
    void theme.painted;
    const term = terminal;
    if (!term) return;
    term.options.theme = terminalTheme();
    term.options.minimumContrastRatio = terminalContrast();
    const family = terminalFont();
    if (family === term.options.fontFamily) return;
    void fontReady(family).then(() => {
      if (terminal !== term) return;
      term.options.fontFamily = family;
      relayout?.();
    });
  });

  const connector = $derived(connect);

  $effect(() => {
    const container = host;
    const open = connector;
    const pty = windowsPty;
    if (!container) return;
    const family = terminalFont();
    let unmount: (() => void) | null = null;
    let live = true;
    void fontReady(family).then(() => {
      if (live) unmount = untrack(() => mount(container, open, pty, family));
    });
    return () => {
      live = false;
      unmount?.();
    };
  });

  const mount = (container: HTMLDivElement, open: TerminalConnector, pty: typeof windowsPty, family: string) => {
    const term = new Terminal({
      fontFamily: family,
      fontSize: FONT_SIZE,
      lineHeight: LINE_HEIGHT,
      cursorBlink: true,
      scrollback: SCROLLBACK,
      allowProposedApi: true,
      rescaleOverlappingGlyphs: true,
      theme: terminalTheme(),
      minimumContrastRatio: terminalContrast(),
      linkHandler: { activate: activateLink, hover: hoverLink, leave: leaveLink, allowNonHttpProtocols: true },
      ...(pty ? { windowsPty: pty } : {}),
    });
    const fit = new FitAddon();
    const search = new SearchAddon();
    term.loadAddon(fit);
    term.loadAddon(search);
    term.loadAddon(new UnicodeGraphemesAddon());
    term.loadAddon(new WebLinksAddon(activateLink, { hover: hoverLink, leave: leaveLink }));
    const clipboard = term.parser.registerOscHandler(CLIPBOARD_OSC, writeClipboard);
    const sharedLinks = term.registerLinkProvider(
      sharedLinkProvider(term, () => (server ? backend.schemeOf(server) : ""), { activate: activateLink, hover: hoverLink, leave: leaveLink }),
    );
    term.open(container);
    const textarea = term.textarea;
    textarea?.setAttribute("autocomplete", "off");
    const raw = () => window.AndroidKeys?.raw(true);
    const cooked = () => window.AndroidKeys?.raw(false);
    textarea?.addEventListener("focus", raw);
    textarea?.addEventListener("blur", cooked);

    let webgl: WebglAddon | null = new WebglAddon();
    let exactCanvas: MutationObserver | null = null;
    try {
      term.loadAddon(webgl);
      exactCanvas = keepDeviceSized(container.querySelector<HTMLCanvasElement>(".xterm-screen canvas:not([class])"));
      webgl.onContextLoss(() => {
        exactCanvas?.disconnect();
        webgl?.dispose();
        webgl = null;
      });
    } catch {
      webgl?.dispose();
      webgl = null;
    }

    fit.fit();
    terminal = term;
    finder = search;

    term.attachCustomKeyEventHandler((event) => {
      if (event.type !== "keydown") return true;
      if (escapeCloses(event)) return false;
      if (shortcuts.answers(signature(event), appShortcuts)) return false;
      if (shortcutHandled(term, event)) return false;
      return !(event.ctrlKey && event.key === "Tab");
    });

    const syncRail = () => {
      if (!rail || !railSpan || !rail.clientHeight) return;
      const buffer = term.buffer.active;
      const lineHeight = rail.clientHeight / term.rows;
      railSpan.style.height = `${lineHeight * buffer.length}px`;
      const top = lineHeight * buffer.viewportY;
      if (Math.abs(rail.scrollTop - top) >= 1) rail.scrollTop = top;
    };
    followRail = () => {
      if (!rail || !rail.clientHeight) return;
      const line = Math.round((rail.scrollTop * term.rows) / rail.clientHeight);
      if (line !== term.buffer.active.viewportY) term.scrollToLine(line);
    };
    const parsed = term.onWriteParsed(() => {
      takesPaste = term.modes.bracketedPasteMode;
      syncRail();
    });
    const switched = term.buffer.onBufferChange(syncRail);
    const scrolled = term.onScroll(syncRail);

    let wanted = { cols: term.cols, rows: term.rows };
    let shared: typeof wanted | null = null;

    const layout = () => {
      const proposed = fit.proposeDimensions();
      if (!proposed || !proposed.cols || !proposed.rows) return;
      if (proposed.cols !== wanted.cols || proposed.rows !== wanted.rows) {
        wanted = { cols: proposed.cols, rows: proposed.rows };
        current.resize(wanted.cols, wanted.rows);
      }
      const shown = shared ?? wanted;
      if (shown === wanted) fit.fit();
      else if (term.cols !== shown.cols || term.rows !== shown.rows) term.resize(shown.cols, shown.rows);
      const scale = Math.min(1, wanted.cols / shown.cols, wanted.rows / shown.rows);
      reduced = scale < 1;
      if (term.element) term.element.style.transform = reduced ? `scale(${scale})` : "";
      syncRail();
    };

    onStatus?.("connecting");
    const current = open(
      {
        onData: (bytes) => term.write(bytes),
        onStatus: (status) => onStatus?.(status),
        onSize: (cols, rows) => {
          shared = { cols, rows };
          layout();
        },
      },
      term.cols,
      term.rows,
    );
    link = current;
    relayout = layout;

    let enablingFocus = false;
    const focusMode = term.parser.registerCsiHandler({ prefix: "?", final: "h" }, (params) => {
      enablingFocus = params.some((param) => (Array.isArray(param) ? param.includes(FOCUS_MODE) : param === FOCUS_MODE));
      return false;
    });
    const typed = term.onData((data) => {
      if (enablingFocus && FOCUS_REPORTS.has(data)) {
        enablingFocus = false;
        return;
      }
      current.send(encoder.encode(data));
    });
    const binary = term.onBinary((data) =>
      current.send(Uint8Array.from(data, (char) => char.charCodeAt(0) & 0xff)),
    );
    const resized = term.onResize(syncRail);
    const titled = term.onTitleChange((title) => onTitle?.(title));

    const screen = container.querySelector<HTMLElement>(".xterm-screen");
    let pointer: number | null = null;
    let lastX = 0;
    let lastY = 0;
    let lastAt = 0;
    let carry = 0;
    let speed = 0;
    let gliding = 0;

    const cellHeight = () => (screen && term.rows ? screen.clientHeight / term.rows : 0);

    const stop = () => {
      if (gliding) cancelAnimationFrame(gliding);
      gliding = 0;
      speed = 0;
      carry = 0;
    };

    const appScrolls = () => term.modes.mouseTrackingMode !== "none" || term.buffer.active.type === "alternate";

    const wheel = (lines: number) => {
      for (let line = 0; line < Math.abs(lines); line++) {
        screen?.dispatchEvent(
          new WheelEvent("wheel", {
            deltaY: Math.sign(lines),
            deltaMode: WheelEvent.DOM_DELTA_LINE,
            clientX: lastX,
            clientY: lastY,
            bubbles: true,
            cancelable: true,
          }),
        );
      }
    };

    const shift = (pixels: number, cell: number) => {
      carry += pixels;
      const lines = Math.trunc(carry / cell);
      if (!lines) return;
      carry -= lines * cell;
      if (appScrolls()) wheel(lines);
      else term.scrollLines(lines);
    };

    const blocked = () => {
      if (appScrolls()) return false;
      const buffer = term.buffer.active;
      return speed < 0 ? buffer.viewportY <= 0 : buffer.viewportY >= buffer.baseY;
    };

    const glide = (previous: number) => {
      gliding = requestAnimationFrame((now) => {
        const cell = cellHeight();
        const elapsed = Math.min(FRAME_CAP_MS, now - previous);
        if (cell <= 0 || Math.abs(speed) < GLIDE_FLOOR || blocked()) {
          stop();
          return;
        }
        shift(speed * elapsed, cell);
        speed *= Math.exp(-elapsed / GLIDE_DECAY_MS);
        glide(now);
      });
    };

    const onTouchStart = (event: TouchEvent) => {
      stop();
      if (event.touches.length !== 1) {
        pointer = null;
        return;
      }
      pointer = event.touches[0].identifier;
      lastX = event.touches[0].clientX;
      lastY = event.touches[0].clientY;
      lastAt = event.timeStamp;
    };

    const onTouchMove = (event: TouchEvent) => {
      const touch = Array.from(event.touches).find((item) => item.identifier === pointer);
      const cell = cellHeight();
      if (!touch || cell <= 0) return;
      const travelled = lastY - touch.clientY;
      const elapsed = event.timeStamp - lastAt;
      lastX = touch.clientX;
      lastY = touch.clientY;
      lastAt = event.timeStamp;
      shift(travelled, cell);
      if (elapsed > 0) speed = speed * (1 - SPEED_WEIGHT) + (travelled / elapsed) * SPEED_WEIGHT;
    };

    const onTouchEnd = (event: TouchEvent) => {
      const released = pointer !== null;
      pointer = null;
      if (!released || Math.abs(speed) < GLIDE_FLOOR || event.timeStamp - lastAt > GLIDE_GRACE_MS) {
        stop();
        return;
      }
      glide(performance.now());
    };

    container.addEventListener("touchstart", onTouchStart, { passive: true });
    container.addEventListener("touchmove", onTouchMove, { passive: true });
    container.addEventListener("touchend", onTouchEnd, { passive: true });
    container.addEventListener("touchcancel", onTouchEnd, { passive: true });

    let settle: ReturnType<typeof setTimeout> | null = null;
    const observer = new ResizeObserver(() => {
      if (settle !== null) clearTimeout(settle);
      settle = setTimeout(() => {
        settle = null;
        if (container.clientWidth > 0 && container.clientHeight > 0) layout();
      }, FIT_SETTLE_MS);
    });
    observer.observe(container);

    if (autofocus || pendingFocus) {
      pendingFocus = false;
      term.focus();
    }

    return () => {
      if (settle !== null) clearTimeout(settle);
      textarea?.removeEventListener("focus", raw);
      textarea?.removeEventListener("blur", cooked);
      if (document.activeElement === textarea) cooked();
      stop();
      container.removeEventListener("touchstart", onTouchStart);
      container.removeEventListener("touchmove", onTouchMove);
      container.removeEventListener("touchend", onTouchEnd);
      container.removeEventListener("touchcancel", onTouchEnd);
      observer.disconnect();
      focusMode.dispose();
      typed.dispose();
      binary.dispose();
      resized.dispose();
      titled.dispose();
      parsed.dispose();
      switched.dispose();
      scrolled.dispose();
      followRail = null;
      clipboard.dispose();
      sharedLinks.dispose();
      exactCanvas?.disconnect();
      webgl?.dispose();
      current.close();
      finding = false;
      finder = null;
      term.dispose();
      terminal = null;
      takesPaste = false;
      relayout = null;
      reduced = false;
      link = null;
    };
  };
</script>

<div
  role="presentation"
  {@attach fileDrop({ accepts: () => upload !== null, drop: (files) => void sendFiles(files) })}
  onpastecapture={(event) => {
    claim();
    onPaste(event);
  }}
  onkeydowncapture={claim}
  onbeforeinputcapture={claim}
  onwheelcapture={claim}
  onpointerdowncapture={takeOver}
  onmousedowncapture={keepSelection}
  onmouseupcapture={keepSelection}
  onmousemovecapture={keepSelection}
  oncontextmenu={onContextMenu}
  class="relative h-full w-full overflow-hidden bg-terminal py-3 pl-3.5"
>
  <div
    bind:this={host}
    class="h-full overflow-hidden touch-none"
    style:margin-right="{Math.max(0, railWidth - XTERM_GUTTER)}px"
  ></div>
  {#if railWidth}
    <div
      bind:this={rail}
      onscroll={() => followRail?.()}
      class="absolute inset-y-0 right-0 overflow-x-hidden overflow-y-auto"
      style:width="{railWidth}px"
    >
      <div bind:this={railSpan} class="w-px"></div>
    </div>
  {/if}
  {#if finding && finder}
    <TerminalFind search={finder} request={findRequest} onClose={closeFind} />
  {/if}
  <DropOverlay framed />
</div>

{#if externalLink}
  <ExternalLinkDialog url={externalLink} onDismiss={() => (externalLink = null)} />
{/if}

<ContextMenu bind:this={outsideMenu}>
  {#snippet children(uri: string)}
    <LinkMenuItems href={uri} onOpen={() => openLink(uri, null, true)} />
  {/snippet}
</ContextMenu>

{#if linkMenu}
  {const shared = $derived(linkMenu.shared)}
  {const actions = $derived(sharedLinkActions({ preview: shared, mention: (path) => mention([path]) }))}
  <FileActionsPopup title={shared.name} {actions} at={linkMenu.at} onDismiss={() => (linkMenu = null)} />
{/if}
