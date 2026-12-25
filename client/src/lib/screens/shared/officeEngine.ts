import type { DocxScrollViewer } from "@silurus/ooxml/docx";
import type { PptxScrollViewer } from "@silurus/ooxml/pptx";
import type { FontSource, HyperlinkTarget, XlsxViewer, XlsxWorkbook } from "@silurus/ooxml/xlsx";
import type { OfficeKind } from "$lib/data/previewKind";
import { openExternal } from "$lib/platform";
import { EXTERNAL_LINK } from "$lib/ui/webLink";
import type { DocumentHandle } from "./documentTools.svelte";
import { OFFICE_FACES, PLAIN_SUBSTITUTIONS } from "./officeFonts";

export interface OfficeDocument extends DocumentHandle {
  scale: () => number;
  place: () => number[];
  restore: (place: number[]) => Promise<void> | void;
  close: () => void;
}

export interface OfficeOptions {
  password: string | undefined;
  inline: boolean;
  zoomable: boolean;
  onscale: (scale: number) => void;
}

type Viewer = DocxScrollViewer | PptxScrollViewer | XlsxViewer;
type Fonts = Pick<typeof import("@silurus/ooxml/docx"), "fontFiles" | "officeFontSubstitutions">;
type Opener = (host: HTMLElement, bytes: ArrayBuffer, options: OfficeOptions) => Promise<OfficeDocument>;

const NATURAL_SCALE = 1;
const PAGE_GAP = 12;
const PAGES = { gap: PAGE_GAP, enableTextSelection: true, zoomMin: 0.25, zoomMax: 5 };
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

const fontsOf = ({ fontFiles, officeFontSubstitutions }: Fonts): FontSource[] => [
  fontFiles({ faces: OFFICE_FACES, substitutions: [...officeFontSubstitutions, ...PLAIN_SUBSTITUTIONS] }),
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
  [...host.querySelectorAll<HTMLElement>("*")].find((node) => /auto|scroll/.test(getComputedStyle(node).overflowY));

const scrolledPages = (
  host: HTMLElement,
  viewer: DocxScrollViewer | PptxScrollViewer,
): Pick<OfficeDocument, "place" | "restore"> => ({
  place: () => [viewer.getScale(), scrollerIn(host)?.scrollTop ?? 0, scrollerIn(host)?.scrollLeft ?? 0],
  restore: async ([scale, top, left]) => {
    viewer.setScale(scale);
    await viewer.waitUntilLayoutComplete();
    scrollerIn(host)?.scrollTo({ top, left });
  },
});

const openDocument: Opener = async (host, bytes, { password, zoomable, onscale }) => {
  const [engine, { legacyDoc }, { odt }, extras] = await Promise.all([
    import("@silurus/ooxml/docx"),
    import("@silurus/ooxml-legacy-office/doc"),
    import("@silurus/ooxml-opendocument/odt"),
    renderers(),
  ]);
  const source = await engine.DocxDocument.load(bytes, {
    ...extras,
    legacyDoc,
    odt,
    password,
    fonts: fontsOf(engine),
    mode: "worker",
    progressiveLayout: true,
  });
  const viewer = engine.DocxScrollViewer.fromDocument(host, source, {
    ...PAGES,
    enableZoom: zoomable,
    onScaleChange: onscale,
    onHyperlinkClick: following(({ ref }) => {
      const page = source.getBookmarkPage(ref);
      if (page !== undefined) viewer.scrollToPage(page);
    }),
  }) as DocxScrollViewer;
  const fit = () => {
    viewer.fitWidth();
    if (viewer.getScale() > NATURAL_SCALE) viewer.setScale(NATURAL_SCALE);
  };
  fit();
  return {
    ...handleOf(viewer),
    fit,
    ...scrolledPages(host, viewer),
    close: () => {
      viewer.destroy();
      source.destroy();
    },
  };
};

const openSlides: Opener = async (host, bytes, { password, zoomable, onscale }) => {
  const [engine, { legacyPpt }, { odp }, extras] = await Promise.all([
    import("@silurus/ooxml/pptx"),
    import("@silurus/ooxml-legacy-office/ppt"),
    import("@silurus/ooxml-opendocument/odp"),
    renderers(),
  ]);
  const viewer = new engine.PptxScrollViewer(host, {
    ...extras,
    ...PAGES,
    legacyPpt,
    odp,
    password,
    fonts: fontsOf(engine),
    mode: "worker",
    progressiveLayout: true,
    enableMediaPlayback: true,
    enableZoom: zoomable,
    onScaleChange: onscale,
    onHyperlinkClick: following(({ slideIndex }) => {
      if (slideIndex !== undefined) viewer.scrollToSlide(slideIndex);
    }),
  });
  await viewer.load(bytes);
  const fit = () => {
    viewer.fitWidth();
    const wide = viewer.getScale();
    viewer.fitPage();
    const whole = viewer.getScale();
    if (whole < wide) viewer.setScale(whole * (1 - (PAGE_GAP * 2) / host.clientHeight));
  };
  fit();
  return {
    ...handleOf(viewer),
    fit,
    ...scrolledPages(host, viewer),
    close: () => viewer.destroy(),
  };
};

const cellOf = async (workbook: XlsxWorkbook, sheet: number, ref: string) => {
  const { definedNames = [] } = await workbook.getWorksheet(sheet);
  const named = definedNames.find(({ name }) => name.toLowerCase() === ref.toLowerCase());
  const [, name, cell] = CELL.exec(named?.formula ?? ref) ?? [];
  if (!cell) return null;
  const target = name ? workbook.sheetNames.indexOf(name.replaceAll("''", "'")) : sheet;
  return target < 0 ? null : { sheet: target, cell: cell.replaceAll("$", "") };
};

const openSheet: Opener = async (host, bytes, { password, inline, onscale }) => {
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
    password,
    fonts: fontsOf(engine),
    mode: "worker",
  });
  const viewer = engine.XlsxViewer.fromWorkbook(host, workbook, {
    hiddenSheetMode: "skip",
    showZoomSlider: !inline,
    onScaleChange: onscale,
    onHyperlinkClick: following(({ ref }) => {
      void cellOf(workbook, viewer.sheetIndex, ref).then(async (target) => {
        if (!target) return;
        await viewer.goToSheet(target.sheet);
        await viewer.scrollToCell(target.cell);
      });
    }),
  }) as XlsxViewer;
  return {
    ...handleOf(viewer),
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
      viewer.destroy();
      workbook.destroy();
    },
  };
};

const OPENERS: Record<OfficeKind, Opener> = { document: openDocument, sheet: openSheet, slides: openSlides };

export const openOffice = (kind: OfficeKind, ...args: Parameters<Opener>): Promise<OfficeDocument> => OPENERS[kind](...args);

export type OfficeFailure = "locked" | "rejected" | "unsupported";

const FAILURES: Record<string, OfficeFailure> = { encrypted: "locked", "invalid-password": "rejected" };

export const officeFailure = (error: unknown): OfficeFailure =>
  FAILURES[(error as { code?: string } | null)?.code ?? ""] ?? "unsupported";
