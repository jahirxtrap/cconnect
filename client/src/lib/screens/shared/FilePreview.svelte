<script lang="ts">
  import ArrowLeft from "@lucide/svelte/icons/arrow-left";
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical";
  import Maximize2 from "@lucide/svelte/icons/maximize-2";
  import Search from "@lucide/svelte/icons/search";
  import TableOfContents from "@lucide/svelte/icons/table-of-contents";
  import Type from "@lucide/svelte/icons/type";
  import type { Snippet } from "svelte";
  import type { PreviewLinks, PreviewRequest } from "$lib/app/navigation.svelte";
  import type { DatabaseFileSource } from "$lib/data/databaseModels";
  import type { DrawingSource } from "$lib/markdown/drawing";
  import { formatPercent } from "$lib/data/format";
  import { fileNameOf, parentPath } from "$lib/data/paths";
  import { isOffice, previewKindOf, readsAsText, type PreviewKind } from "$lib/data/previewKind";
  import { languageOf } from "$lib/markdown/highlighter";
  import { wikiLinks } from "$lib/markdown/render";
  import { serverSettings } from "$lib/data/serverSettings.svelte";
  import { settings } from "$lib/data/settings.svelte";
  import { fallbackOf, revised, withoutFallback } from "$lib/data/url";
  import { t } from "$lib/i18n/index.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { fileInfoAvailable } from "$lib/services/fileInfo";
  import { createHttp } from "$lib/services/http";
  import { devicePixels, sizedImage } from "$lib/services/imageSize";
  import { readText } from "$lib/services/fileText";
  import { imageSrc, reloadFrame, servedSrc, startsAs, type FileFailure } from "$lib/services/mediaSource";
  import { createRemoteFilesApi } from "$lib/services/remoteFilesApi";
  import { remoteFileOf } from "$lib/services/remoteFileUrl";
  import type { FileChange } from "$lib/services/sessionsApi";
  import { createSharedApi, relativeFromUrl, videoStillOf, type FileApi } from "$lib/services/sharedApi";
  import { copyText } from "$lib/platform/clipboard";
  import CenterViewToggle from "$lib/screens/chat/CenterViewToggle.svelte";
  import DatabaseFile from "$lib/screens/databases/DatabaseFile.svelte";
  import { isMobile } from "$lib/platform";
  import { pdfScreenAvailable } from "$lib/platform/androidPdf";
  import { layout } from "$lib/platform/layout.svelte";
  import { paneRole } from "$lib/screens/chat/paneSurface";
  import { panes } from "$lib/screens/chat/panes.svelte";
  import { mentionInChat } from "$lib/screens/chat/mention";
  import { tabs } from "$lib/screens/chat/tabs.svelte";
  import { SharedWatch } from "$lib/services/sharedWatch.svelte";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import CodeView from "$lib/ui/CodeView.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import { drawingActions } from "$lib/ui/drawingActions";
  import DrawingView from "$lib/ui/DrawingView.svelte";
  import MarkdownText from "$lib/ui/MarkdownText.svelte";
  import PaneHeader from "$lib/screens/chat/PaneHeader.svelte";
  import { holdTitleBarCover } from "$lib/app/titleBarCover.svelte";
  import { FULL_VIEW_CLASS } from "$lib/screens/chat/paneChrome";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { TEXT_VIEWPORT_CLASS, viewportScrollbar } from "$lib/ui/scrollbar";
  import FileActionItems from "$lib/ui/FileActionItems.svelte";
  import FileActionsPopup from "$lib/ui/FileActionsPopup.svelte";
  import type { InfoSection } from "$lib/ui/infoSections";
  import { copyImageEntries, FILE_ACTIONS, fileEntries, type FileActionEntry } from "$lib/ui/sharedFileActions";
  import { menuPointOf, type MenuPoint } from "$lib/ui/menuSurface";
  import PageFrame from "$lib/ui/PageFrame.svelte";
  import { pageZoom } from "$lib/ui/pageZoom.svelte";
  import ZoomMenu from "$lib/ui/ZoomMenu.svelte";
  import { useShortcut } from "$lib/platform/useShortcut.svelte";
  import TabPager, { TAB_PAGE_CLASS } from "$lib/ui/TabPager.svelte";
  import ZoomPane from "$lib/ui/ZoomPane.svelte";
  import MediaPlayer from "$lib/ui/MediaPlayer.svelte";
  import AudioStage from "$lib/ui/AudioStage.svelte";
  import { OWN_SWIPE } from "$lib/ui/swipe";
  import BookView from "./BookView.svelte";
  import { DocumentTools } from "./documentTools.svelte";
  import FileInfoDialog from "./FileInfoDialog.svelte";
  import GallerySlide, { GALLERY_KINDS } from "./GallerySlide.svelte";
  import GalleryStrip from "./GalleryStrip.svelte";
  import NativePdfScreen from "./NativePdfScreen.svelte";
  import OfficeView from "./OfficeView.svelte";
  import PdfView from "./PdfView.svelte";
  import UnshownFile from "./UnshownFile.svelte";

  interface Props {
    url: string;
    filename: string;
    onClose: () => void;
    onDelete?: (() => void) | null;
    embedded?: boolean;
    onExpand?: (() => void) | null;
    extraActions?: FileActionEntry[];
    actions?: Snippet<[boolean]>;
    onCopyPath?: (() => void) | null;
    added?: number[];
    removed?: Record<number, string[]>;
    current?: number[];
    anchor?: number | null;
    change?: FileChange | null;
    ready?: boolean;
    revision?: number;
    forcedKind?: PreviewKind | null;
    links?: PreviewLinks | null;
    gallery?: PreviewRequest[] | null;
    onPick?: ((index: number) => void) | null;
    databaseFile?: DatabaseFileSource | null;
    drawing?: DrawingSource | null;
    file?: Blob | null;
    facts?: InfoSection[];
  }

  interface Shown {
    base: string;
    name: string;
    body: string | null;
    large: boolean;
    added: number[];
    removed: Record<number, string[]>;
    current: number[];
    anchor: number | null;
  }

  const {
    url,
    filename,
    onClose,
    onDelete = null,
    embedded = false,
    onExpand = null,
    extraActions = [],
    actions,
    onCopyPath = null,
    added = [],
    removed = {},
    current = [],
    anchor = null,
    change = null,
    ready = true,
    revision = 0,
    forcedKind = null,
    links = null,
    gallery = null,
    onPick = null,
    databaseFile = null,
    drawing = null,
    file = null,
    facts = [],
  }: Props = $props();

  const SERVED_KINDS: PreviewKind[] = ["html", "database"];
  const PLAYED_KINDS: PreviewKind[] = ["audio", "video"];
  const PDF_RESIZE_SETTLE_MS = 300;
  const PDF_MARK = "%PDF-";

  const centered = paneRole() === "center";
  const nativePdf = $derived((!embedded || centered) && !isMobile && !layout.mobile);
  const androidPdf = $derived(!embedded && pdfScreenAvailable());

  const refitOnResize = (node: HTMLIFrameElement) => {
    let timer: ReturnType<typeof setTimeout> | null = null;
    let width = 0;
    const observer = new ResizeObserver(([entry]) => {
      const next = Math.round(entry.contentRect.width);
      if (!width || next === width) {
        width = next;
        return;
      }
      width = next;
      if (timer !== null) clearTimeout(timer);
      timer = setTimeout(() => {
        timer = null;
        reloadFrame(node);
      }, PDF_RESIZE_SETTLE_MS);
    });
    observer.observe(node);
    return () => {
      observer.disconnect();
      if (timer !== null) clearTimeout(timer);
    };
  };

  let told = $state.raw<{ base: string; kind: PreviewKind } | null>(null);
  let arrived = $state.raw<Pick<Shown, "base" | "name" | "body" | "large"> | null>(null);
  let shown = $state<Shown | null>(null);
  let failure = $state<FileFailure | null>(null);
  let loadedFor = $state<string | null>(null);
  let refusedFor = $state<string | null>(null);
  let version = $state(0);
  let formatted = $state(settings.markdownPreviewFormatted);
  let menu = $state(false);
  let menuAt = $state<MenuPoint | null>(null);
  let confirmingDelete = $state(false);
  let describing = $state(false);
  let continuing = $state(false);
  let stageHeight = $state(0);
  let drawn = $state<SVGSVGElement | null>(null);

  const fail = (reason: FileFailure = "damaged") => (failure = reason);

  const BODY_CLASS = "flex min-h-0 flex-1 flex-col";
  const FRAME_CLASS = `${BODY_CLASS} overflow-hidden rounded-panel`;
  const PANE_SIDES_CLASS = `${FRAME_CLASS} mx-(--page-inset)`;
  const PANE_FRAME_CLASS = `${PANE_SIDES_CLASS} mb-(--page-inset)`;
  const TEXT_SCROLL_CLASS = `${TEXT_VIEWPORT_CLASS} selectable min-h-0 flex-1`;

  const kind = $derived.by(() => {
    const own = forcedKind ?? (told?.base === base ? told.kind : previewKindOf(filename));
    return file && SERVED_KINDS.includes(own) ? "text" : own;
  });

  const tools = new DocumentTools();

  const zoom = $derived.by(() => {
    if (kind === "html") {
      return { value: pageZoom.value, home: 1, step: (way: number) => pageZoom.step(way), reset: () => pageZoom.reset() };
    }
    if (!tools.ready) return null;
    return { value: tools.scale, home: tools.home, step: (way: number) => tools.zoom(way), reset: () => tools.fit() };
  });
  const zoomable = () => zoom !== null;

  useShortcut("zoom.in", () => zoom?.step(1), zoomable, "preview");
  useShortcut("zoom.out", () => zoom?.step(-1), zoomable, "preview");
  useShortcut("zoom.reset", () => zoom?.reset(), zoomable, "preview");
  useShortcut("window.find", () => tools.show(), () => tools.ready, "preview");

  const strip = $derived(
    gallery && gallery.length > 1 && onPick
      ? { items: gallery, onPick, index: gallery.findIndex((item) => item.url === url) }
      : null,
  );

  const whereabouts = $derived.by(() => {
    const place = strip ? { at: strip.index + 1, total: strip.items.length } : tools.place;
    if (place && place.total > 1) return `${place.at} / ${place.total}`;
    return tools.progress === null ? null : formatPercent(tools.progress);
  });

  const pickPage = (index: number, carry = false) => {
    if (!strip || index === strip.index || index < 0 || index >= strip.items.length) return;
    continuing = carry;
    strip.onPick(index);
  };

  const advance = () => {
    if (strip) pickPage(strip.index + 1, true);
  };

  const stepGallery = (step: number) => {
    if (strip) pickPage(strip.index + step);
  };

  const playsAt = (index: number): boolean => {
    const item = strip?.items[index];
    return !!item && PLAYED_KINDS.includes(item.kind ?? previewKindOf(item.name));
  };

  const playNear = (position: number, step: number) =>
    strip && position === strip.index && playsAt(position + step) ? () => pickPage(position + step, true) : null;
  const paneClass = $derived(strip ? PANE_SIDES_CLASS : PANE_FRAME_CLASS);
  const bodyClass = $derived(readsAsText(kind) || kind === "database" ? BODY_CLASS : embedded ? paneClass : FRAME_CLASS);
  const prose = $derived(shown !== null && previewKindOf(shown.name) === "markdown" && formatted);
  const lined = $derived(readsAsText(kind) && !failure && typeof shown?.body === "string" && !prose);
  const owner = $derived(backend.profileOf(url));
  const shared = createSharedApi(createHttp(() => owner));
  const chatReads = $derived(owner?.id === panes.focusedChat.environment?.id);
  const relative = $derived(relativeFromUrl(url, owner));
  const databaseSource = $derived(databaseFile ?? (relative === null ? null : { project: null, path: relative }));

  const remote = $derived.by(() => {
    const found = remoteFileOf(url, owner);
    return found && { path: found.path, api: createRemoteFilesApi(owner, found.place) };
  });

  const saveToShared = $derived.by(() => {
    const source = remote;
    return source && (() => source.api.toShared(source.path));
  });

  const attach = $derived.by(() => {
    const path = relative;
    const save = saveToShared;
    if ((!path && !save) || !chatReads || !panes.focusedChat.takesAttachments) return null;
    return async () => {
      const target = panes.focusedTab;
      if (!target) return;
      const attached = save ? await save() : path;
      if (attached) tabs.stateFor(target).addSharedAttachments([{ path: attached, name: save ? fileNameOf(attached) : filename }]);
    };
  });

  const copyPath = $derived.by(() => {
    if (onCopyPath) return onCopyPath;
    const copyFrom = (api: FileApi, path: string) => () =>
      void api.absolutePaths([path]).then((paths) => paths && copyText(paths[0]));
    if (relative !== null) return copyFrom(shared, relative);
    return remote && copyFrom(remote.api, remote.path);
  });

  const mention = $derived(
    relative === null || !chatReads || panes.focusedChat.media
      ? null
      : () => void shared.absolutePaths([relative]).then((paths) => paths && mentionInChat(paths[0])),
  );

  const imageMenu = (event: MouseEvent) => {
    event.preventDefault();
    const at = menuPointOf(event);
    if (at) menuAt = at;
    else menu = true;
  };

  const menuActions = $derived.by(() => {
    const entries: FileActionEntry[] = [
      ...extraActions,
      ...(drawing
        ? drawingActions(() => drawn, filename, drawing)
        : fileEntries(FILE_ACTIONS, file ? { blob: file } : { url }, filename)),
    ];
    entries.push(...copyImageEntries(base, filename));
    if (describable) entries.push({ id: "info", run: () => (describing = true) });
    if (saveToShared) entries.push({ id: "saveToShared", run: saveToShared });
    if (attach) entries.push({ id: "attach", run: attach });
    if (mention) entries.push({ id: "mention", run: mention });
    if (copyPath) entries.push({ id: "copyPath", run: copyPath });
    if (onDelete) entries.push({ id: "delete", run: () => (confirmingDelete = true) });
    return entries;
  });
  const base = $derived(withoutFallback(url));
  const stamp = $derived(version + revision);
  const source = $derived(revised(base, stamp));
  const fallback = $derived(fallbackOf(url));
  const loaded = $derived(loadedFor === source);
  const describable = $derived(fileInfoAvailable(base));
  const still = $derived(kind === "video" ? videoStillOf(base) : null);
  const videoPoster = $derived(still && stageHeight ? sizedImage(still, devicePixels(stageHeight)) : null);

  $effect(() => serverSettings.ensure());

  $effect(() => {
    const target = source;
    const requested = base;
    const name = filename;
    if (!readsAsText(kind)) {
      arrived = null;
      shown = null;
      return;
    }
    failure = null;
    const leaving = new AbortController();
    void readText(target, name, leaving.signal)
      .then((contents) => {
        if (leaving.signal.aborted) return;
        if (contents.kind === null || contents.kind === "text") {
          arrived = { base: requested, name, body: contents.kind && contents.text, large: contents.large === true };
        } else told = { base: requested, kind: contents.kind };
      })
      .catch(() => {
        if (!leaving.signal.aborted) fail();
      });
    return () => leaving.abort();
  });

  $effect(() => {
    const target = source;
    if (kind !== "pdf" || !nativePdf) return;
    let current = true;
    void startsAs(target, PDF_MARK).then((readable) => {
      if (current && !readable) fail();
    });
    return () => {
      current = false;
    };
  });

  $effect(() => {
    if (arrived === null || arrived.base !== base || !ready) return;
    shown = { ...arrived, added, removed, current, anchor };
  });

  $effect(() => {
    void url;
    failure = null;
    version = 0;
  });

  $effect(() => {
    const path = relative;
    if (!path) return;
    const server = owner;
    const watch = new SharedWatch(() => server);
    const folder = parentPath(path);
    const name = fileNameOf(path);
    let signature: string | null = null;
    watch.connect();
    watch.watch(folder);
    const stop = $effect.root(() => {
      $effect(() => {
        const entries = watch.entries;
        if (!entries) return;
        const entry = entries.find((item) => item.name === name);
        const next = entry ? `${entry.size}:${entry.modified}` : "";
        if (signature === null) signature = next;
        else if (signature !== next) {
          signature = next;
          version++;
          failure = null;
        }
      });
    });
    return () => {
      stop();
      watch.close();
    };
  });
</script>

{#snippet toolbar()}
  {#if whereabouts}
    <span class="px-1.5 text-label-sm whitespace-nowrap text-on-surface-variant tabular-nums">{whereabouts}</span>
  {/if}
  {@render actions?.(lined)}
  {#if centered}
    <CenterViewToggle />
  {/if}
  {#if onExpand}
    <TooltipIconButton label={t("EXPAND")} onclick={onExpand}>
      <Maximize2 />
    </TooltipIconButton>
  {/if}
  {#if kind === "markdown" && !change}
    <TooltipIconButton
      label={t("FORMATTED_VIEW")}
      active={formatted}
      onclick={() => {
        formatted = !formatted;
        settings.markdownPreviewFormatted = formatted;
      }}
    >
      <Type />
    </TooltipIconButton>
  {/if}
  {#if tools.contents}
    <TooltipIconButton label={t("DOCUMENT_CONTENTS")} onclick={tools.contents}>
      <TableOfContents />
    </TooltipIconButton>
  {/if}
  {#if tools.ready}
    <TooltipIconButton label={t("SEARCH")} active={tools.finding} onclick={() => (tools.finding ? tools.close() : tools.show())}>
      <Search />
    </TooltipIconButton>
  {/if}
  <PopupMenu
    open={menu}
    onOpenChange={(value) => (menu = value)}
    label={t("MORE_OPTIONS")}
  >
    {#snippet triggerChild(props)}
      <TooltipIconButton label={t("MORE_OPTIONS")} {...props}>
        <EllipsisVertical />
      </TooltipIconButton>
    {/snippet}
    {#if zoom}
      <ZoomMenu zoom={zoom.value} home={zoom.home} onZoom={zoom.step} onReset={zoom.reset} />
    {/if}
    <FileActionItems actions={menuActions} />
  </PopupMenu>
{/snippet}

{#snippet code(text: string, first: number, added: number[], removed: Record<number, string[]>, current: number[], anchor: number | null)}
  <CodeView
    {text}
    {first}
    lang={languageOf(filename)}
    {added}
    {removed}
    {current}
    {anchor}
    numbers={settings.codeLineNumbers}
    class={TEXT_SCROLL_CLASS}
  />
{/snippet}

{#snippet body()}
  {#if change}
    {@render code(change.text, change.first, change.added, change.removed, current, anchor)}
  {:else if kind === "drawing" && drawing}
    <ZoomPane class="min-h-0 flex-1">
      <DrawingView svg={drawing.svg()} bind:drawn class="size-full select-none *:size-full" />
    </ZoomPane>
  {:else if failure}
    <UnshownFile url={base} {filename} {failure} class="flex-1" />
  {:else if kind === "image"}
    <ZoomPane class="min-h-0 flex-1">
      <img
        {@attach imageSrc(() => ({
          url: source,
          fallback,
          onload: () => (loadedFor = source),
          onerror: fail,
        }))}
        alt={filename}
        draggable="false"
        oncontextmenu={imageMenu}
        class="h-full w-full object-contain"
      />
      {#if !loaded}
        <CenteredProgress class="absolute inset-0" />
      {/if}
    </ZoomPane>
  {:else if kind === "video"}
    <div bind:clientHeight={stageHeight} class="flex min-h-0 flex-1 flex-col">
      <MediaPlayer
        url={source}
        kind="video"
        title={filename}
        poster={videoPoster}
        zoomable
        onerror={fail}
        class="min-h-0 flex-1"
      />
    </div>
  {:else if kind === "audio"}
    <AudioStage url={source} {base} {filename} onerror={fail} />
  {:else if kind === "pdf"}
    {#if nativePdf}
      <iframe
        {@attach servedSrc(() => ({ url: source, onerror: fail }))}
        {@attach refitOnResize}
        title={filename}
        class="min-h-0 w-full flex-1 border-0"
      ></iframe>
    {:else if androidPdf && refusedFor !== source}
      <NativePdfScreen url={source} {tools} onerror={(missing) => (missing ? fail() : (refusedFor = source))} />
    {:else}
      <PdfView url={source} {tools} onerror={() => fail()} />
    {/if}
  {:else if isOffice(kind)}
    <OfficeView url={source} {filename} {kind} {tools} onerror={fail} />
  {:else if kind === "book"}
    <BookView url={source} {base} {filename} {tools} remembered={!file} onerror={() => fail()} />
  {:else if kind === "database"}
    {#if databaseSource}
      <DatabaseFile source={databaseSource} {filename} {embedded} revision={stamp} {onExpand} />
    {:else}
      <UnshownFile url={base} {filename} failure="unsupported" class="flex-1" />
    {/if}
  {:else if kind === "html"}
    <PageFrame url={source} name={filename} title={filename} zoomable class="min-h-0 w-full flex-1" />
  {:else if shown === null}
    <CenteredProgress class="flex-1" />
  {:else if shown.body === null}
    <UnshownFile url={base} {filename} failure={shown.large ? "large" : "unsupported"} class="flex-1" />
  {:else if prose}
    {#key shown.base}
      <div {@attach viewportScrollbar} class="{TEXT_SCROLL_CLASS} overflow-y-auto px-2.5 py-3">
        <MarkdownText
          text={links?.wiki ? wikiLinks(shown.body) : shown.body}
          linkTarget={links?.resolve ?? null}
          flavor="document"
          fileUrl={url}
        />
      </div>
    {/key}
  {:else}
    {#key shown.base}
      {@render code(shown.body, 1, shown.added, shown.removed, shown.current, shown.anchor)}
    {/key}
  {/if}
{/snippet}

{#snippet content()}
  <div class={bodyClass}>
    {#if strip}
      <TabPager selected={strip.index} onSelect={pickPage} class="min-h-0 flex-1">
        {#each strip.items as item, position (position)}
          {const near = $derived(Math.abs(position - strip.index) <= 1)}
          <div class="{TAB_PAGE_CLASS} min-h-0 snap-always">
            {#if position === strip.index && !GALLERY_KINDS.includes(kind)}
              {#key url}
                {@render body()}
              {/key}
            {:else if near}
              <GallerySlide
                {item}
                active={position === strip.index}
                revision={position === strip.index ? stamp : 0}
                autoplay={continuing && position === strip.index}
                onEnded={advance}
                onPrevious={playNear(position, -1)}
                onNext={playNear(position, 1)}
                onmenu={position === strip.index ? imageMenu : undefined}
              />
            {/if}
          </div>
        {/each}
      </TabPager>
    {:else}
      {#key url}
        {@render body()}
      {/key}
    {/if}
  </div>
  {#if strip}
    <GalleryStrip items={strip.items} index={strip.index} onStep={stepGallery} onPick={(index) => pickPage(index)} />
  {/if}
{/snippet}

{#if embedded}
  <div class="relative flex h-full min-h-0 flex-col bg-background text-on-surface">
    <PaneHeader title={filename} onBack={onClose} actions={toolbar} />
    {@render content()}
  </div>
{:else}
  <div {...OWN_SWIPE} data-full-view {@attach holdTitleBarCover} class="{FULL_VIEW_CLASS} {androidPdf && kind === 'pdf' ? 'pdf-screen-root' : ''}">
    <AppTopBar title={t(kind === "drawing" ? "DRAWING" : "VIEW")} subtitle={filename} fileSubtitle actions={toolbar}>
      {#snippet navigationIcon()}
        <TooltipIconButton label={t("BACK")} onclick={onClose}>
          <ArrowLeft />
        </TooltipIconButton>
      {/snippet}
    </AppTopBar>
    {@render content()}
  </div>
{/if}

{#if menuAt}
  <FileActionsPopup title={filename} actions={menuActions} at={menuAt} onDismiss={() => (menuAt = null)} />
{/if}

{#if describing && describable}
  <FileInfoDialog url={base} {filename} {facts} onDismiss={() => (describing = false)} />
{/if}

{#if confirmingDelete && onDelete}
  <ConfirmDialog
    title={t("DELETE")}
    text={t("DELETE_FILE_CONFIRM", filename)}
    confirmLabel={t("DELETE")}
    danger
    onConfirm={() => {
      confirmingDelete = false;
      onDelete();
      onClose();
    }}
    onDismiss={() => (confirmingDelete = false)}
  />
{/if}
