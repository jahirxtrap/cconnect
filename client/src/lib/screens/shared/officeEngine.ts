import type { DocxDocument, DocxScrollViewer } from "@silurus/ooxml/docx";
import type { PptxScrollViewer } from "@silurus/ooxml/pptx";
import type { FontSource, HyperlinkTarget, XlsxSheetViewer, XlsxWorkbook } from "@silurus/ooxml/xlsx";
import type { OfficeKind } from "$lib/data/previewKind";
import { openExternal } from "$lib/platform";
import { EXTERNAL_LINK } from "$lib/ui/webLink";
import type { PagePlace } from "$lib/platform/androidPdf";
import type { DocumentHandle, DocumentSheet } from "./documentTools.svelte";
import { officeFaces, PLAIN_SUBSTITUTIONS } from "./officeFonts";
import { keepDrawnPages } from "./officePages";
import { zoomPages, zoomSheet, type Anchor, type Pinned } from "./officeZoom";
import { drawInTurns } from "./pageTurns";
import { isRtf, rtfToDocx } from "./rtfToDocx";

export interface OfficeHeading {
  label: string;
  depth: number;
  page: number;
}

export interface OfficeDocument extends DocumentHandle {
  scale: () => number;
  place: () => number[];
  restore: (place: number[]) => Promise<void> | void;
  close: () => void;
  sheets?: DocumentSheet[];
  openSheet?: (index: number) => Promise<void>;
  headings?: () => Promise<OfficeHeading[]>;
  openPage?: (page: number) => void;
}

export interface OfficeOptions {
  signal: AbortSignal;
  password: string | undefined;
  zoomable: boolean;
  shrinks: boolean;
  onscale: (scale: number) => void;
  onplace: (place: PagePlace) => void;
  onsheet: (index: number) => void;
}

type Viewer = DocxScrollViewer | PptxScrollViewer | XlsxSheetViewer;
type Fonts = Pick<typeof import("@silurus/ooxml/docx"), "fontFiles" | "officeFontSubstitutions">;
type Opener = (host: HTMLElement, bytes: ArrayBuffer, options: OfficeOptions) => Promise<OfficeDocument>;

const NATURAL_SCALE = 1;
const ZOOM_MIN = 0.25;
const ZOOM_MAX = 5;
const PIXELS_PER_POINT = 96 / 72;
const SHEET_HEADER = { width: 50, height: 22 };
const DENSE_SCALE = 2;
const PAGES_AHEAD = 6;
const PAGES = {
  gap: 8,
  paddingTop: 0,
  paddingBottom: 0,
  paddingLeft: 0,
  paddingRight: 0,
  pageShadow: false as const,
  background: "var(--c-surface-variant)",
  enableTextSelection: true,
  zoomMin: ZOOM_MIN,
  zoomMax: ZOOM_MAX,
};
const CELL = /^(?:'?(.+?)'?!)?\$?([a-z]{1,3}\$?\d+)/i;

const renderers = async () => {
  const [{ chartEx }, { math }, { regionMap }, { threeD }, { tiff }] = await Promise.all([
    import("@silurus/ooxml/chart-ex"),
    import("@silurus/ooxml/math"),
    import("@silurus/ooxml/region-map"),
    import("@silurus/ooxml/three-d"),
    import("@silurus/ooxml/tiff"),
  ]);
  return { chartEx, math, regionMap, threeD, tiff };
};

const fontsOf = async ({ fontFiles, officeFontSubstitutions }: Fonts): Promise<FontSource[]> => [
  fontFiles({ faces: await officeFaces(), substitutions: [...officeFontSubstitutions, ...PLAIN_SUBSTITUTIONS] }),
];

const following = (inside: (target: Extract<HyperlinkTarget, { kind: "internal" }>) => void) => (target: HyperlinkTarget) => {
  if (target.kind === "internal") inside(target);
  else if (EXTERNAL_LINK.test(target.url)) openExternal(target.url);
};

const handleOf = (viewer: Viewer): DocumentHandle & Pick<OfficeDocument, "scale"> => ({
  find: async (query) => (await viewer.findText(query)).length,
  step: async (forward) => (await (forward ? viewer.findNext() : viewer.findPrev()))?.matchIndex ?? -1,
  clearFind: () => viewer.clearFind(),
  resize: (scale) => viewer.setScale(scale),
  fit: () => viewer.fitWidth(),
  scale: () => viewer.getScale(),
});

const scrollerIn = (host: HTMLElement) =>
  [...host.querySelectorAll<HTMLElement>("*")].find((node) => /auto|scroll/.test(getComputedStyle(node).overflowY)) ?? host;

const between = (scale: number, least: number, most: number) => Math.min(most, Math.max(least, scale));

const scrolledPages = (
  box: HTMLElement,
  viewer: DocxScrollViewer | PptxScrollViewer,
  anchor: Anchor,
  home: () => number,
  least: () => number,
  { zoomable, shrinks }: OfficeOptions,
  close: () => void,
): OfficeDocument => {
  const within = (scale: number) =>
    shrinks ? between(scale, ZOOM_MIN, ZOOM_MAX) : between(scale, least(), home() * ZOOM_MAX);
  const resize = (scale: number) => viewer.setScale(within(scale));
  const fit = () => {
    viewer.setScale(home());
    box.scrollLeft = 0;
  };
  const stopZoom = zoomable ? zoomPages(box, viewer, anchor, home, within) : null;
  fit();
  return {
    ...handleOf(viewer),
    resize,
    fit,
    place: () => [viewer.getScale(), box.scrollTop, box.scrollLeft],
    restore: async ([scale, top, left]) => {
      viewer.setScale(scale);
      await viewer.waitUntilLayoutComplete();
      box.scrollTo({ top, left });
    },
    close: () => {
      stopZoom?.();
      close();
    },
  };
};

const followPlace = (host: HTMLElement, onplace: OfficeOptions["onplace"]) => {
  let page = 0;
  let total = 0;
  let ended = false;
  const tell = () => {
    if (total) onplace({ at: ended ? total : page + 1, total });
  };
  const scrolled = ({ target }: Event) => {
    const { scrollTop, clientHeight, scrollHeight } = target as HTMLElement;
    ended = scrollTop > 0 && scrollTop + clientHeight >= scrollHeight - 1;
    tell();
  };
  host.addEventListener("scroll", scrolled, { capture: true, passive: true });
  return {
    page: () => page,
    moved: (index: number, count: number, counted: boolean) => {
      page = index;
      total = counted ? count : 0;
      tell();
    },
    stop: () => host.removeEventListener("scroll", scrolled, { capture: true }),
  };
};

const codeOf = (error: unknown) => (error as { code?: string } | null)?.code ?? "";

const SEALED = "unsupported-encryption";
const COMPOUND_MARK = 0xe011cfd0;
const SECTOR_BYTES = 512;
const WORD_MARK = 0xa5ec;
const WORD_FLAGS_AT = 10;
const WORD_ENCRYPTED = 0x100;

/** Whether an old Word file says it is encrypted, which its reader takes for one it does not know. */
const sealedWord = (bytes: ArrayBuffer): boolean => {
  const view = new DataView(bytes);
  if (bytes.byteLength < SECTOR_BYTES || view.getUint32(0, true) !== COMPOUND_MARK) return false;
  for (let at = SECTOR_BYTES; at + SECTOR_BYTES <= bytes.byteLength; at += SECTOR_BYTES) {
    if (view.getUint16(at, true) === WORD_MARK) return (view.getUint16(at + WORD_FLAGS_AT, true) & WORD_ENCRYPTED) !== 0;
  }
  return false;
};

const headingsOf = async (source: DocxDocument): Promise<OfficeHeading[]> => {
  const placed = (await source.getOutline()).flatMap(({ text, level, pageIndex }) =>
    pageIndex === undefined || !text.trim() ? [] : [{ label: text.trim(), level, page: pageIndex }],
  );
  const top = Math.min(...placed.map(({ level }) => level));
  return placed.map(({ label, level, page }) => ({ label, depth: level - top, page }));
};

const openDocument: Opener = async (host, bytes, options) => {
  const { signal, password, zoomable, onscale, onplace } = options;
  if (sealedWord(bytes)) throw Object.assign(new Error(SEALED), { code: SEALED });
  const [engine, { legacyDoc }, { odt }, extras] = await Promise.all([
    import("@silurus/ooxml/docx"),
    import("@silurus/ooxml-legacy-office/doc"),
    import("@silurus/ooxml-opendocument/odt"),
    renderers(),
  ]);
  const source = await engine.DocxDocument.load(isRtf(bytes) ? rtfToDocx(bytes) : bytes, {
    ...extras,
    legacyDoc,
    odt,
    signal,
    password,
    fonts: await fontsOf(engine),
    mode: "worker",
    progressiveLayout: true,
  });
  const place = followPlace(host, onplace);
  const viewer = engine.DocxScrollViewer.fromDocument(host, source, {
    ...PAGES,
    enableZoom: zoomable,
    onScaleChange: onscale,
    onVisiblePageChange: place.moved,
    onHyperlinkClick: following(({ ref }) => {
      const page = source.getBookmarkPage(ref);
      if (page !== undefined) viewer.scrollToPage(page);
    }),
  }) as DocxScrollViewer;
  drawInTurns(source, place.page, (page) => viewer["_slots"].get(page));
  keepDrawnPages(viewer["_scroller"]);
  viewer["_viewport"].overscan = () => (viewer.getScale() * devicePixelRatio > DENSE_SCALE ? 1 : PAGES_AHEAD);
  viewer["_widestPageWidthPt"] = () => source.pageSize(0).widthPt;
  viewer.relayout();
  const box = scrollerIn(host);
  const widest = () => Math.max(...Array.from({ length: source.pageCount }, (_, page) => source.pageSize(page).widthPt));
  const fitting = (width: number) => Math.min(NATURAL_SCALE, box.clientWidth / (width * PIXELS_PER_POINT));
  const home = () => fitting(source.pageSize(0).widthPt);
  const least = () => fitting(widest());
  const anchor: Anchor = (around) => (viewer["_zoom"].pendingAnchor = around);
  const pages = scrolledPages(box, viewer, anchor, home, least, options, () => {
    place.stop();
    viewer.destroy();
    source.destroy();
  });
  return {
    ...pages,
    headings: () => viewer.waitUntilLayoutComplete().then(() => headingsOf(source)),
    openPage: (page) => viewer.scrollToPage(page),
  };
};

const openSlides: Opener = async (host, bytes, options) => {
  const { password, zoomable, onscale, onplace } = options;
  const [engine, { legacyPpt }, { odp }, extras] = await Promise.all([
    import("@silurus/ooxml/pptx"),
    import("@silurus/ooxml-legacy-office/ppt"),
    import("@silurus/ooxml-opendocument/odp"),
    renderers(),
  ]);
  const place = followPlace(host, onplace);
  const viewer = new engine.PptxScrollViewer(host, {
    ...extras,
    ...PAGES,
    onVisibleSlideChange: place.moved,
    legacyPpt,
    odp,
    password,
    fonts: await fontsOf(engine),
    progressiveLayout: true,
    enableMediaPlayback: true,
    enableZoom: zoomable,
    onScaleChange: onscale,
    onHyperlinkClick: following(({ slideIndex }) => {
      if (slideIndex !== undefined) viewer.scrollToSlide(slideIndex);
    }),
  });
  keepDrawnPages(viewer["_scroller"]);
  await viewer.load(bytes);
  const box = scrollerIn(host);
  viewer.fitWidth();
  const width = box.clientWidth / viewer.getScale();
  viewer.fitPage();
  const height = box.clientHeight / viewer.getScale();
  const fitted = () => Math.min(box.clientWidth / width, box.clientHeight / height);
  const anchor: Anchor = (around) => (viewer["_zoom"].pendingAnchor = around);
  return scrolledPages(box, viewer, anchor, fitted, fitted, options, () => {
    place.stop();
    viewer.destroy();
  });
};

const cellOf = async (workbook: XlsxWorkbook, sheet: number, ref: string) => {
  const { definedNames = [] } = await workbook.getWorksheet(sheet);
  const named = definedNames.find(({ name }) => name.toLowerCase() === ref.toLowerCase());
  const [, name, cell] = CELL.exec(named?.formula ?? ref) ?? [];
  if (!cell) return null;
  const target = name ? workbook.sheetNames.indexOf(name.replaceAll("''", "'")) : sheet;
  return target < 0 ? null : { sheet: target, cell: cell.replaceAll("$", "") };
};

const openSheet: Opener = async (host, bytes, { signal, password, zoomable, onscale, onsheet }) => {
  const [engine, { legacyXls }, { ods }, extras] = await Promise.all([
    import("@silurus/ooxml/xlsx"),
    import("@silurus/ooxml-legacy-office/xls"),
    import("@silurus/ooxml-opendocument/ods"),
    renderers(),
  ]);
  const workbook = await engine.XlsxWorkbook.load(bytes, {
    ...extras,
    legacyXls,
    ods,
    signal,
    password,
    fonts: await fontsOf(engine),
  });
  const canvas = document.createElement("canvas");
  canvas.style.cssText = "width: 100%; height: 100%";
  host.append(canvas);
  let frozen: Pick<Awaited<ReturnType<XlsxWorkbook["getWorksheet"]>>, "freezeRows" | "freezeCols"> | null = null;
  const follow = async (index: number) => (frozen = await workbook.getWorksheet(index));
  const viewer = engine.XlsxSheetViewer.fromWorkbook(canvas, workbook, {
    hiddenSheetMode: "skip",
    selectionColor: "var(--c-accent)",
    zoomMin: ZOOM_MIN,
    zoomMax: ZOOM_MAX,
    onScaleChange: onscale,
    onSheetChange: (index) => {
      void follow(index);
      onsheet(index);
    },
    onHyperlinkClick: following(({ ref }) => {
      void cellOf(workbook, viewer.sheetIndex, ref).then(async (target) => {
        if (!target) return;
        await viewer.goToSheet(target.sheet);
        await viewer.scrollToCell(target.cell);
      });
    }),
  }) as XlsxSheetViewer;
  await viewer.goToSheet(viewer.sheetIndex);
  await follow(viewer.sheetIndex);
  const pinned = (): Pinned => {
    const scale = viewer.getScale();
    const { freezeRows = 0, freezeCols = 0 } = frozen ?? {};
    const { left, top } = canvas.getBoundingClientRect();
    const last = viewer.getCellViewportRect({ row: freezeRows || 1, col: freezeCols || 1 });
    const header = { width: SHEET_HEADER.width * scale, height: SHEET_HEADER.height * scale };
    return {
      header,
      width: freezeCols && last ? last.x + last.width - left : header.width,
      height: freezeRows && last ? last.y + last.height - top : header.height,
    };
  };
  const anchor: Anchor = (around) => (viewer["engine"]._pendingZoomAnchor = around);
  const within = (scale: number) => between(scale, ZOOM_MIN, ZOOM_MAX);
  const stopZoom = zoomable ? zoomSheet(host, canvas, viewer, anchor, within, pinned) : null;
  return {
    ...handleOf(viewer),
    sheets: workbook.sheetNames.map((name, index) => ({ name, index })).filter(({ index }) => !workbook.isHidden(index)),
    openSheet: (index) => viewer.goToSheet(index),
    fit: () => viewer.setScale(NATURAL_SCALE),
    place: () => {
      const { x, y } = viewer.getViewportOffset();
      return [viewer.sheetIndex, viewer.getScale(), x, y];
    },
    restore: async ([sheet, scale, x, y]) => {
      await viewer.goToSheet(Math.min(sheet, viewer.sheetCount - 1));
      viewer.setScale(scale);
      await viewer.setViewportOffset({ x, y });
    },
    close: () => {
      stopZoom?.();
      viewer.destroy();
      workbook.destroy();
    },
  };
};

const OPENERS: Record<OfficeKind, Opener> = { document: openDocument, sheet: openSheet, slides: openSlides };

const FOREIGN = "not-ooxml";
const PACKAGE_MARK = 0x504b;

const isPackage = (bytes: ArrayBuffer) => bytes.byteLength > 2 && new DataView(bytes).getUint16(0) === PACKAGE_MARK;

export const openOffice = async (kind: OfficeKind, ...args: Parameters<Opener>): Promise<OfficeDocument> => {
  const packed = isPackage(args[1]);
  try {
    return await OPENERS[kind](...args);
  } catch (error) {
    throw packed && codeOf(error) === FOREIGN ? new Error(FOREIGN) : error;
  }
};

export type OfficeFailure = "locked" | "rejected" | "sealed" | "damaged" | "unsupported";

const FAILURES: Record<string, OfficeFailure> = {
  encrypted: "locked",
  "invalid-password": "rejected",
  [SEALED]: "sealed",
  [FOREIGN]: "unsupported",
  "legacy-binary-format": "unsupported",
  "unsupported-content": "unsupported",
};

export const officeFailure = (error: unknown): OfficeFailure => FAILURES[codeOf(error)] ?? "damaged";
