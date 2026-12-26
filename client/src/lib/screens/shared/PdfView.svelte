<script lang="ts">
  import type { PDFDocumentLoadingTask } from "pdfjs-dist";
  import type { EventBus, PDFLinkService, PDFViewer } from "pdfjs-dist/web/pdf_viewer.mjs";
  import "pdfjs-dist/web/pdf_viewer.css";
  import { openExternal } from "$lib/platform";
  import { nativePdfAvailable, openNativePdf, type NativePdf } from "$lib/platform/androidPdf";
  import { arrivesLater, serveFile, type ServedFile } from "$lib/services/mediaSource";
  import { loadPdfjs } from "$lib/services/pdfPages";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import { OWN_LINKS } from "$lib/ui/linkOwner";
  import { besideHeld, heldIn, touchZoom } from "$lib/ui/touchZoom";
  import { EXTERNAL_LINK } from "$lib/ui/webLink";
  import { wheelZoomFactor } from "$lib/ui/wheelZoom";
  import type { DocumentTools } from "./documentTools.svelte";
  import { nativePages, paintless, type Gesture } from "./pdfNativePages";
  import UnlockView from "./UnlockView.svelte";

  interface Props {
    url: string;
    tools: DocumentTools;
    onerror: (missing: boolean) => void;
    zoomable?: boolean;
  }

  interface Engine {
    pdfjs: typeof import("pdfjs-dist");
    view: PDFViewer;
    links: PDFLinkService;
    eventBus: EventBus;
  }

  interface Lock {
    wrong: boolean;
    checking: boolean;
    answer: (password: string) => void;
  }

  interface Pinch {
    zoom: number;
    factor: number;
    x: number;
    y: number;
    dx: number;
    dy: number;
    across: (dx: number, factor: number) => number;
    down: (dy: number, factor: number) => number;
    beside: { page: HTMLElement; shift: (factor: number) => number }[];
  }

  const { url, tools, onerror, zoomable = true }: Props = $props();

  const HOME_ZOOM = 1;
  const MAX_ZOOM = 5;
  const DOUBLE_TAP_ZOOM = 2.5;
  const DRAWING_DELAY = 250;
  const SHARPEN_INTERVAL = 150;
  const SCALE_STEPS = 100;
  const SCALE_SLACK = 1 / SCALE_STEPS / SCALE_STEPS;
  const MAX_ROUND_UNIT = 8;
  const ALIGN_SLACK = 0.01;
  const HALF = 2;

  let container = $state<HTMLDivElement | null>(null);
  let pages = $state<HTMLDivElement | null>(null);
  let loading = $state(true);
  let zoom = $state(HOME_ZOOM);
  let leastZoom = $state(HOME_ZOOM);
  let engine = $state.raw<Engine | null>(null);
  let locked = $state.raw<Lock | null>(null);
  let password = "";

  const overflows = $derived(zoom > leastZoom);

  let pageWidth = 0;
  let drawnUnit = { ratio: 0, unit: 0 };
  let onscreen = false;
  let sharpened = 0;
  let settleTimer: ReturnType<typeof setTimeout> | null = null;

  let pinch: Pinch | null = null;
  let painter: ReturnType<typeof nativePages> | null = null;

  const clamp = (value: number) => Math.min(MAX_ZOOM, Math.max(leastZoom, value));

  const measure = (view: PDFViewer) => {
    const widths = Array.from({ length: view.pagesCount }, (_, index) => view.getPageView(index).width as number);
    const share = widths[0] / Math.max(...widths);
    const least = share > 1 - 1 / SCALE_STEPS ? HOME_ZOOM : share;
    if (Math.abs(least - leastZoom) > SCALE_SLACK) leastZoom = least;
  };

  const roundUnit = () => {
    const ratio = window.devicePixelRatio || 1;
    if (drawnUnit.ratio === ratio && drawnUnit.unit > 0) return drawnUnit.unit;
    const drawn = parseFloat(pages?.querySelector<HTMLElement>(".page")?.style.getPropertyValue("--scale-round-x") ?? "");
    if (drawn > 0) {
      drawnUnit = { ratio, unit: drawn };
      return drawn;
    }
    for (let unit = 1; unit <= MAX_ROUND_UNIT; unit++) {
      if (Math.abs(ratio * unit - Math.round(ratio * unit)) < 1 / SCALE_STEPS) return unit;
    }
    return 1;
  };

  const target = () => {
    if (!container || !pageWidth) return null;
    const unit = roundUnit();
    return ((Math.ceil(container.clientWidth / unit) * unit + ALIGN_SLACK) / pageWidth) * zoom;
  };

  const center = () => {
    const box = container;
    if (!box || (overflows && zoom !== HOME_ZOOM)) return;
    const width = overflows ? (pages?.querySelector<HTMLElement>(".page")?.offsetWidth ?? 0) : box.scrollWidth;
    box.scrollLeft = (width - box.clientWidth) / HALF;
  };

  const scaleTo = (scale: number, origin?: [number, number]) => {
    const view = engine?.view;
    if (!view || Math.abs(scale - view.currentScale) < 1 / SCALE_STEPS) return;
    view.updateScale({ scaleFactor: scale / view.currentScale, drawingDelay: DRAWING_DELAY, origin });
    center();
  };

  const drifted = (view: PDFViewer, scale: number) =>
    Math.abs(scale - view.currentScale) > (zoom > HOME_ZOOM ? 1 / SCALE_STEPS : SCALE_SLACK);

  const apply = (view: PDFViewer, scale: number) => {
    const resized = scale !== view.currentScale;
    view.currentScale = scale;
    if (resized || !overflows) center();
  };

  const settle = () => {
    if (settleTimer !== null) clearTimeout(settleTimer);
    settleTimer = setTimeout(() => {
      settleTimer = null;
      const view = engine?.view;
      const scale = target();
      if (view && scale !== null && drifted(view, scale)) apply(view, scale);
    }, DRAWING_DELAY);
  };

  const refit = () => {
    const view = engine?.view;
    const scale = target();
    if (!view || loading || scale === null) return;
    const now = performance.now();
    if (onscreen && now - sharpened >= SHARPEN_INTERVAL) {
      sharpened = now;
      apply(view, scale);
    } else {
      scaleTo(scale);
    }
    settle();
  };

  const zoomTo = (next: number, origin: [number, number]) => {
    zoom = clamp(next);
    const scale = target();
    if (scale === null) return;
    scaleTo(scale, origin);
    settle();
  };

  const zoomAt = (next: number, clientX: number, clientY: number) => {
    const box = container;
    if (!box) return;
    const rect = box.getBoundingClientRect();
    zoomTo(next, [clientX - rect.left, clientY - rect.top]);
  };

  const grip = (x: number, y: number) => {
    const box = container;
    const host = pages;
    if (!box || !host) return;
    const rect = box.getBoundingClientRect();
    const content = host.getBoundingClientRect();
    const at = { x: box.scrollLeft + x - rect.left, y: box.scrollTop + y - rect.top };
    const sheet = pageAt(at.x, at.y)?.div.getBoundingClientRect() ?? content;
    const reach = (box.clientHeight * zoom) / leastZoom;
    const beside = [...host.querySelectorAll<HTMLElement>(".page")]
      .map((page) => ({ page, frame: page.getBoundingClientRect() }))
      .filter(({ frame }) => frame.width !== sheet.width && frame.bottom > y - reach && frame.top < y + reach)
      .map(({ page, frame }) => ({ page, shift: (factor: number) => besideHeld(frame, sheet, factor, box.clientWidth) }));
    pinch = {
      zoom,
      factor: 1,
      ...at,
      dx: 0,
      dy: 0,
      across: (dx, factor) =>
        heldIn(dx, x, factor, [sheet.left, sheet.right], [rect.left, rect.left + box.clientWidth], 1 / HALF),
      down: (dy, factor) => heldIn(dy, y, factor, [content.top, content.bottom], [rect.top, rect.top + box.clientHeight]),
      beside,
    };
    host.style.transformOrigin = `${pinch.x}px ${pinch.y}px`;
    painter?.follow(gestureOf(pinch));
  };

  const gestureOf = (active: Pinch): Gesture => ({
    factor: active.factor,
    limit: MAX_ZOOM / active.zoom,
    x: active.x,
    y: active.y,
    dx: active.dx,
    dy: active.dy,
  });

  const pageAt = (x: number, y: number) => {
    const view = engine?.view;
    if (!view) return null;
    for (let index = 0; index < view.pagesCount; index++) {
      const div = view.getPageView(index)?.div as HTMLElement | undefined;
      if (!div || y > div.offsetTop + div.offsetHeight) continue;
      return { div, x: (x - div.offsetLeft) / div.offsetWidth, y: (y - div.offsetTop) / div.offsetHeight };
    }
    return null;
  };

  const release = () => {
    const active = pinch;
    const box = container;
    if (!active) return;
    pinch = null;
    if (pages) {
      pages.style.transform = "";
      pages.style.transformOrigin = "";
    }
    for (const { page } of active.beside) page.style.translate = "";
    if (box) {
      const viewX = active.x - box.scrollLeft + active.dx;
      const viewY = active.y - box.scrollTop + active.dy;
      const anchor = pageAt(active.x, active.y);
      if (active.factor !== 1) zoomTo(active.zoom * active.factor, [viewX, viewY]);
      if (anchor) {
        if (overflows) box.scrollLeft = anchor.div.offsetLeft + anchor.x * anchor.div.offsetWidth - viewX;
        box.scrollTop = anchor.div.offsetTop + anchor.y * anchor.div.offsetHeight - viewY;
      }
    }
    painter?.follow(null);
  };

  const stretch = (ratio: number, dx: number, dy: number) => {
    if (!pinch || !pages) return;
    pinch.factor = clamp(pinch.zoom * ratio) / pinch.zoom;
    pinch.dx = pinch.across(dx, pinch.factor);
    pinch.dy = pinch.down(dy, pinch.factor);
    pages.style.transform = `translate(${pinch.dx}px, ${pinch.dy}px) scale(${pinch.factor})`;
    for (const { page, shift } of pinch.beside) page.style.translate = `${shift(pinch.factor) / pinch.factor}px`;
    painter?.follow(gestureOf(pinch));
  };

  const toggleZoom = (x: number, y: number) => zoomAt(zoom === HOME_ZOOM ? DOUBLE_TAP_ZOOM : HOME_ZOOM, x, y);

  const onWheel = (event: WheelEvent) => {
    if (!zoomable || !event.ctrlKey) return;
    event.preventDefault();
    zoomAt(zoom * wheelZoomFactor(event), event.clientX, event.clientY);
  };

  const onClick = (event: MouseEvent) => {
    const link = (event.target as HTMLElement).closest<HTMLAnchorElement>(".annotationLayer a[href]");
    if (!link || !EXTERNAL_LINK.test(link.href)) return;
    event.preventDefault();
    openExternal(link.href);
  };

  $effect(() => {
    const box = container;
    const host = pages;
    if (!box || !host) return;
    let cancelled = false;

    const start = async () => {
      const pdfjs = await loadPdfjs();
      const { EventBus, LinkTarget, PDFLinkService, PDFViewer } = await import("pdfjs-dist/web/pdf_viewer.mjs");
      if (cancelled) return;
      const eventBus = new EventBus();
      const links = new PDFLinkService({ eventBus, externalLinkTarget: LinkTarget.BLANK });
      const view = new PDFViewer({
        container: box,
        viewer: host,
        eventBus,
        linkService: links,
        removePageBorders: true,
        annotationMode: pdfjs.AnnotationMode.ENABLE,
      });
      links.setViewer(view);
      eventBus.on("pagesinit", () => {
        const first = view.getPageView(0);
        pageWidth = first ? first.width / view.currentScale : 0;
        drawnUnit = { ratio: 0, unit: 0 };
        zoom = leastZoom = HOME_ZOOM;
        const scale = target();
        if (scale !== null) apply(view, scale);
        loading = false;
        tools.place = { at: view.currentPageNumber, total: view.pagesCount };
      });
      eventBus.on("pagechanging", ({ pageNumber }: { pageNumber: number }) => {
        tools.place = { at: pageNumber, total: view.pagesCount };
      });
      eventBus.on("pagesloaded", () => measure(view));
      eventBus.on("pagerendered", ({ cssTransform }: { cssTransform: boolean }) => {
        if (cssTransform) return;
        measure(view);
        const scale = target();
        if (scale !== null && drifted(view, scale)) apply(view, scale);
        else if (!overflows) center();
      });
      engine = { pdfjs, view, links, eventBus };
    };

    start().catch(() => {
      if (!cancelled) onerror(false);
    });
    const observer = new ResizeObserver(refit);
    observer.observe(box);
    const visibility = new IntersectionObserver(([entry]) => {
      onscreen = entry.isIntersecting;
    });
    visibility.observe(box);
    const stopZoom = zoomable ? touchZoom(box, { begin: grip, move: stretch, end: release, toggle: toggleZoom }) : null;

    return () => {
      cancelled = true;
      stopZoom?.();
      observer.disconnect();
      visibility.disconnect();
      if (settleTimer !== null) clearTimeout(settleTimer);
      engine = null;
      tools.place = null;
    };
  });

  $effect(() => {
    const current = engine;
    const source = url;
    if (!current) return;
    let cancelled = false;
    let task: PDFDocumentLoadingTask | null = null;
    let served: ServedFile | null = null;
    let native: NativePdf | null = null;
    loading = true;

    const open = async () => {
      const file = await serveFile(source);
      if (cancelled) {
        file.close();
        return;
      }
      served = file;
      native = nativePdfAvailable() ? await openNativePdf(file.src).catch(() => null) : null;
      if (cancelled) {
        native?.close();
        return;
      }
      task = current.pdfjs.getDocument({ url: native?.file ?? file.src });
      task.onPassword = (answer: (password: string) => void, reason: number) => {
        const wrong = reason === current.pdfjs.PasswordResponses.INCORRECT_PASSWORD;
        const unlock = (typed: string) => {
          password = typed;
          if (locked) locked = { ...locked, checking: true };
          answer(typed);
        };
        if (password && !wrong) unlock(password);
        else locked = { wrong, checking: false, answer: unlock };
      };
      const document_ = await task.promise;
      if (cancelled) return;
      locked = null;
      if (native && pages && container) {
        paintless(document_);
        painter = nativePages(native, current.view, current.eventBus, container, pages);
      }
      current.view.setDocument(document_);
      current.links.setDocument(document_);
    };

    open().catch((error) => {
      if (!cancelled) onerror(arrivesLater(error));
    });

    return () => {
      cancelled = true;
      void task?.destroy();
      served?.close();
      if (painter) painter.destroy();
      else native?.close();
      painter = null;
    };
  });
</script>

<div {...OWN_LINKS} class="relative min-h-0 flex-1">
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div
    bind:this={container}
    class="absolute inset-0 touch-pan-x touch-pan-y overscroll-contain {loading ? '' : 'bg-surface-variant'} {overflows
      ? 'overflow-auto'
      : 'overflow-x-hidden overflow-y-auto'}"
    onwheel={onWheel}
    onclick={onClick}
  >
    <div bind:this={pages} class="pdfViewer"></div>
  </div>
  {#if locked}
    <UnlockView wrong={locked.wrong} checking={locked.checking} onUnlock={locked.answer} />
  {:else if loading}
    <CenteredProgress class="absolute inset-0" />
  {/if}
</div>
