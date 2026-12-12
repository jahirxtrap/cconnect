<script lang="ts">
  import { FitAddon } from "@xterm/addon-fit";
  import { WebLinksAddon } from "@xterm/addon-web-links";
  import { WebglAddon } from "@xterm/addon-webgl";
  import { Terminal } from "@xterm/xterm";
  import { untrack } from "svelte";
  import { localPreview, openFilePreview, openSharedLink, previewTakesEscape, sharedLinkActions } from "$lib/app/filePreview";
  import type { PreviewRequest } from "$lib/app/navigation.svelte";
  import { linkedFileName } from "$lib/data/format";
  import { fileNameOf } from "$lib/data/paths";
  import { isInstallLink } from "$lib/data/installRequest";
  import { clipboardFiles } from "$lib/data/pastedFile";
  import type { TerminalConnector, TerminalLink, TerminalStatus } from "$lib/data/terminalLink";
  import { isDesktop, isTouch } from "$lib/platform";
  import { copyText, pasteText } from "$lib/platform/clipboard";
  import { clipboardImages } from "$lib/platform/pastedContent";
  import DropOverlay from "$lib/ui/DropOverlay.svelte";
  import ExternalLinkDialog from "$lib/ui/ExternalLinkDialog.svelte";
  import FileActionItems from "$lib/ui/FileActionItems.svelte";
  import { fileDrop } from "$lib/ui/fileDrop";
  import { menuPointOf, type MenuPoint } from "$lib/ui/menuSurface";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import SharedLinkActionsDialog from "$lib/ui/SharedLinkActionsDialog.svelte";
  import { openWebLink } from "$lib/ui/webLink";
  import { defaultKeys, shortcuts, signature } from "$lib/platform/shortcuts.svelte";
  import { installOffers } from "$lib/screens/install/installOffers.svelte";
  import { backend, type Profile } from "$lib/services/backend.svelte";
  import { chatTerminalImage, type PtyInfo } from "$lib/services/terminalApi";
  import { theme } from "$lib/design/theme.svelte";
  import { keepDeviceSized } from "./deviceCanvas";
  import { sharedLinkProvider } from "./sharedLinks";
  import { FONT_SIZE, LINE_HEIGHT, terminalContrast, terminalTheme } from "./theme";
  import "@xterm/xterm/css/xterm.css";

  interface Props {
    connect: TerminalConnector;
    autofocus?: boolean;
    reserved?: string[];
    pty?: PtyInfo | null;
    upload?: ((file: File) => Promise<string | null>) | null;
    server?: Profile | null;
    onStatus?: (status: TerminalStatus) => void;
    onTitle?: (title: string) => void;
  }

  const {
    connect,
    autofocus = true,
    reserved = [],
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
  const LEFT_BUTTON = 0;
  const RIGHT_BUTTON = 2;
  const NATIVE_PASTE = defaultKeys("terminal.paste");

  let host = $state<HTMLDivElement | null>(null);
  let terminal: Terminal | null = null;
  let link: TerminalLink | null = null;
  let pendingFocus = false;

  const encoder = new TextEncoder();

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

  const openCliImage = async (uri: string, profile: Profile) => {
    const image = await cliImage(uri, profile);
    if (image) openFilePreview(image);
  };

  const showLinkMenu = async (uri: string, at: MenuPoint | null) => {
    const shared = sharedPreview(uri) ?? (server && uri.startsWith(FILE_SCHEME) ? await cliImage(uri, server) : null);
    if (shared) linkMenu = { shared, at };
    return !!shared;
  };

  const openLink = (uri: string, at: MenuPoint | null) => {
    const shared = sharedPreview(uri);
    if (isInstallLink(uri)) installOffers.offerLink(uri);
    else if (shared) openSharedLink(shared, () => (linkMenu = { shared, at }));
    else if (server && uri.startsWith(FILE_SCHEME)) void openCliImage(uri, server);
    else {
      const target = URL.parse(uri);
      if (target && WEB_SCHEMES.has(target.protocol)) openWebLink(target.href, false, (link) => (externalLink = link));
    }
  };

  let externalLink = $state<string | null>(null);

  let hoveredLink: string | null = null;
  let linkMenu = $state<{ shared: PreviewRequest; at: MenuPoint | null } | null>(null);

  const activateLink = (event: MouseEvent, uri: string) => {
    if (event.button === LEFT_BUTTON) openLink(uri, menuPointOf(event));
  };

  const hoverLink = (_event: MouseEvent, uri: string) => {
    hoveredLink = sharedPreview(uri) || uri.startsWith(FILE_SCHEME) ? uri : null;
  };

  const leaveLink = () => {
    hoveredLink = null;
  };

  const quoted = (path: string) => (/\s/.test(path) ? `"${path}"` : path);

  const mention = (paths: string[]) => terminal?.paste(`${paths.map(quoted).join(" ")} `);

  const sendFiles = async (files: File[]) => {
    if (!upload || !files.length) return;
    const paths = (await Promise.all(files.map(upload))).filter((path): path is string => path !== null);
    if (paths.length) mention(paths);
  };

  const pasteClipboard = async (term: Terminal) => {
    const text = await pasteText();
    if (text) term.paste(text);
    else await sendFiles(await clipboardImages());
  };

  const clipboardHandled = (term: Terminal, event: KeyboardEvent) => {
    const action = shortcuts.idFor(signature(event), ["terminal"]);
    if (action === "terminal.copy") return copySelection(term);
    if (action !== "terminal.paste" || !isDesktop) return false;
    if (signature(event) === NATIVE_PASTE) return true;
    event.preventDefault();
    void pasteClipboard(term);
    return true;
  };

  const keepSelection = (event: MouseEvent) => {
    const selected = !!terminal?.hasSelection();
    if (isTouch || (!selected && !hoveredLink)) return;
    const idle = event.type === "mousemove" && event.buttons === 0 && selected;
    if (idle || (event.type !== "mousemove" && event.button === RIGHT_BUTTON)) event.stopPropagation();
  };

  const onContextMenu = (event: MouseEvent) => {
    const term = terminal;
    if (!term || isTouch) return;
    event.preventDefault();
    const otherwise = () => !copySelection(term) && term.modes.mouseTrackingMode === "none" && void pasteClipboard(term);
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
  }

  export function toggleKeyboard() {
    if (document.activeElement?.classList.contains("xterm-helper-textarea")) terminal?.blur();
    else terminal?.focus();
  }

  export function sendKey(bytes: number[]) {
    link?.send(new Uint8Array(bytes));
    terminal?.focus();
  }

  export function disconnect() {
    link?.close();
  }

  $effect(() => {
    void theme.painted;
    if (!terminal) return;
    terminal.options.theme = terminalTheme();
    terminal.options.minimumContrastRatio = terminalContrast();
  });

  const connector = $derived(connect);

  $effect(() => {
    const container = host;
    const open = connector;
    const pty = windowsPty;
    if (container) return untrack(() => mount(container, open, pty));
  });

  const mount = (container: HTMLDivElement, open: TerminalConnector, pty: typeof windowsPty) => {
    const term = new Terminal({
      fontFamily: getComputedStyle(document.documentElement).getPropertyValue("--font-terminal").trim(),
      fontSize: FONT_SIZE,
      lineHeight: LINE_HEIGHT,
      cursorBlink: true,
      scrollback: SCROLLBACK,
      allowProposedApi: true,
      theme: terminalTheme(),
      minimumContrastRatio: terminalContrast(),
      linkHandler: { activate: activateLink, hover: hoverLink, leave: leaveLink, allowNonHttpProtocols: true },
      ...(pty ? { windowsPty: pty } : {}),
    });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.loadAddon(new WebLinksAddon(activateLink, { hover: hoverLink, leave: leaveLink }));
    const sharedLinks = term.registerLinkProvider(
      sharedLinkProvider(term, () => (server ? backend.schemeOf(server) : ""), { activate: activateLink, hover: hoverLink, leave: leaveLink }),
    );
    term.open(container);
    term.textarea?.setAttribute("autocomplete", "off");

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

    term.attachCustomKeyEventHandler((event) => {
      if (event.type !== "keydown") return true;
      if (previewTakesEscape(event)) return false;
      if (event.ctrlKey && !event.altKey && reserved.includes(event.key.toLowerCase())) return false;
      if (clipboardHandled(term, event)) return false;
      return !(event.ctrlKey && event.key === "Tab");
    });

    onStatus?.("connecting");
    const current = open(
      {
        onData: (bytes) => term.write(bytes),
        onStatus: (status) => onStatus?.(status),
      },
      term.cols,
      term.rows,
    );
    link = current;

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
    const resized = term.onResize(({ cols, rows }) => current.resize(cols, rows));
    const titled = term.onTitleChange((title) => onTitle?.(title));

    const screen = container.querySelector<HTMLElement>(".xterm-screen");
    let pointer: number | null = null;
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

    const shift = (pixels: number, cell: number) => {
      carry += pixels;
      const lines = Math.trunc(carry / cell);
      if (!lines) return;
      carry -= lines * cell;
      term.scrollLines(lines);
    };

    const blocked = () => {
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
      lastY = event.touches[0].clientY;
      lastAt = event.timeStamp;
    };

    const onTouchMove = (event: TouchEvent) => {
      const touch = Array.from(event.touches).find((item) => item.identifier === pointer);
      const cell = cellHeight();
      if (!touch || cell <= 0) return;
      const travelled = lastY - touch.clientY;
      const elapsed = event.timeStamp - lastAt;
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
        if (container.clientWidth > 0 && container.clientHeight > 0) fit.fit();
      }, FIT_SETTLE_MS);
    });
    observer.observe(container);

    if (autofocus || pendingFocus) {
      pendingFocus = false;
      term.focus();
    }

    return () => {
      if (settle !== null) clearTimeout(settle);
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
      sharedLinks.dispose();
      exactCanvas?.disconnect();
      webgl?.dispose();
      current.close();
      term.dispose();
      terminal = null;
      link = null;
    };
  };
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
  use:fileDrop={{ accepts: () => upload !== null, drop: (files) => void sendFiles(files) }}
  onpastecapture={onPaste}
  onmousedowncapture={keepSelection}
  onmouseupcapture={keepSelection}
  onmousemovecapture={keepSelection}
  oncontextmenu={onContextMenu}
  class="relative h-full w-full overflow-hidden bg-terminal px-3.5 py-3"
>
  <div bind:this={host} class="h-full w-full overflow-hidden touch-none"></div>
  <DropOverlay framed />
</div>

{#if externalLink}
  <ExternalLinkDialog url={externalLink} onDismiss={() => (externalLink = null)} />
{/if}

{#if linkMenu}
  {@const shared = linkMenu.shared}
  {@const actions = sharedLinkActions({ preview: shared, mention: (path) => mention([path]) })}
  {#if linkMenu.at}
    <PopupMenu open onOpenChange={(open) => !open && (linkMenu = null)} anchor={linkMenu.at} label={shared.name}>
      <FileActionItems {actions} />
    </PopupMenu>
  {:else}
    <SharedLinkActionsDialog filename={shared.name} {actions} onDismiss={() => (linkMenu = null)} />
  {/if}
{/if}
