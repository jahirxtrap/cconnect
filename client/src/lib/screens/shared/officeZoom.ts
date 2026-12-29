import { besideHeld, heldIn, touchZoom, type Span } from "$lib/ui/touchZoom";

interface Point {
  x: number;
  y: number;
}

interface Scalable {
  getScale: () => number;
  setScale: (scale: number) => void;
}

export type Anchor = (around: Point) => void;

interface Sheet extends Scalable {
  getViewportOffset: () => Point;
  setViewportOffset: (offset: Point) => Promise<void>;
}

interface Extent {
  content: Record<keyof Point, Span>;
  view: Record<keyof Point, Span>;
}

interface Held {
  move: (shift: Point, factor: number) => void;
  release: () => void;
}

interface Page {
  node: HTMLElement;
  frame: DOMRect;
}

interface Pages extends Held {
  pages: Page[];
}

interface Settled<Kind extends Held> {
  scale: number;
  focus: Point;
  shift: Point;
  held: Kind;
}

export interface Pinned {
  header: { width: number; height: number };
  width: number;
  height: number;
}

type Within = (scale: number) => number;

const DOUBLE_TAP_ZOOM = 2.5;
const SAME_SCALE = 0.01;
const CENTRE = 0.5;
const STILL: Point = { x: 0, y: 0 };

const inside = (box: HTMLElement, { x, y }: Point): Point => {
  const { left, top } = box.getBoundingClientRect();
  return { x: x - left, y: y - top };
};

const stretch = <Kind extends Held>(
  box: HTMLElement,
  viewer: Scalable,
  within: Within,
  extent: (focus: Point) => Extent,
  hold: (focus: Point, start: number) => Kind,
  settle: (settled: Settled<Kind>) => void,
  toggle?: (at: Point) => void,
) => {
  let held: Kind | null = null;
  let bounds: Extent;
  let focus = STILL;
  let shift = STILL;
  let start = 1;
  let factor = 1;

  return touchZoom(box, {
    begin: (x, y) => {
      held?.release();
      focus = { x, y };
      shift = STILL;
      start = viewer.getScale();
      factor = 1;
      bounds = extent(focus);
      held = hold(focus, start);
    },
    move: (ratio, dx, dy) => {
      factor = within(start * ratio) / start;
      shift = {
        x: heldIn(dx, focus.x, factor, bounds.content.x, bounds.view.x, CENTRE),
        y: heldIn(dy, focus.y, factor, bounds.content.y, bounds.view.y),
      };
      held?.move(shift, factor);
    },
    end: () => {
      if (held) settle({ scale: start * factor, focus, shift, held });
    },
    toggle: toggle && ((x, y) => toggle({ x, y })),
  });
};

const pagesIn = (box: HTMLElement): Page[] =>
  [...box.querySelectorAll<HTMLElement>(":scope > :has(> canvas)")].map((node) => ({ node, frame: node.getBoundingClientRect() }));

const pageUnder = (pages: Page[], { y }: Point): Page | undefined =>
  pages.filter(({ frame }) => frame.top <= y).sort((one, other) => other.frame.top - one.frame.top)[0] ?? pages[0];

const holdPages = (box: HTMLElement, focus: Point, reach: number): Pages => {
  const pages = pagesIn(box).filter(({ frame }) => frame.bottom > focus.y - reach && frame.top < focus.y + reach);
  box.dataset.stretched = "";
  for (const { node, frame } of pages) {
    node.style.willChange = "transform";
    node.style.transformOrigin = `${focus.x - frame.left}px ${focus.y - frame.top}px`;
  }
  const under = pageUnder(pages, focus)?.frame;
  return {
    pages,
    move: ({ x, y }, factor) => {
      for (const { node, frame } of pages) {
        const aside = under ? besideHeld(frame, under, factor, box.clientWidth) : 0;
        node.style.transform = `translate(${x + aside}px, ${y}px) scale(${factor})`;
      }
    },
    release: () => {
      delete box.dataset.stretched;
      for (const { node } of pages) node.style.willChange = node.style.transformOrigin = node.style.transform = "";
    },
  };
};

export const zoomPages = (box: HTMLElement, viewer: Scalable, anchor: Anchor, home: () => number, within: Within) =>
  stretch(
    box,
    viewer,
    within,
    (focus) => {
      const { left, top } = box.getBoundingClientRect();
      const y = top - box.scrollTop;
      const sheet = pageUnder(pagesIn(box), focus)?.frame ?? box.getBoundingClientRect();
      return {
        content: { x: [sheet.left, sheet.right], y: [y, y + box.scrollHeight] },
        view: { x: [left, left + box.clientWidth], y: [top, top + box.clientHeight] },
      };
    },
    (focus, start) => holdPages(box, focus, (box.clientHeight * start) / within(0)),
    ({ scale, focus, shift, held }) => {
      held.release();
      anchor(inside(box, focus));
      viewer.setScale(scale);
      const under = pageUnder(held.pages, focus);
      if (!under?.node.isConnected) return;
      const now = under.node.getBoundingClientRect();
      const grown = now.width / under.frame.width;
      box.scrollBy(
        now.left + (focus.x - under.frame.left) * grown - focus.x - shift.x,
        now.top + (focus.y - under.frame.top) * grown - focus.y - shift.y,
      );
    },
    (at) => {
      const fitted = within(home());
      const away = Math.abs(viewer.getScale() / fitted - 1) > SAME_SCALE;
      anchor(inside(box, at));
      viewer.setScale(away ? fitted : within(fitted * DOUBLE_TAP_ZOOM));
      if (away) box.scrollLeft = 0;
    },
  );

const holdSheet = (box: HTMLElement, canvas: HTMLCanvasElement, focus: Point, { header, width, height }: Pinned): Held => {
  const frame = canvas.getBoundingClientRect();
  const corner = inside(box, { x: frame.left, y: frame.top });
  const density = canvas.width / frame.width;
  const cover = document.createElement("div");
  cover.className = "sheet-cover";
  cover.style.cssText = `left:${corner.x}px;top:${corner.y}px;width:${frame.width}px;height:${frame.height}px`;
  const strip = (wide: number, tall: number, way: "bottom" | "right", thick: number) => {
    const piece = document.createElement("div");
    piece.style.cssText = `width:${wide}px;height:${tall}px;background:linear-gradient(to ${way}, var(--sheet-frame) ${thick}px, white 0)`;
    cover.append(piece);
    return piece;
  };
  const picture = (x: number, y: number, wide: number, tall: number) => {
    const piece = document.createElement("canvas");
    piece.width = Math.max(1, Math.round(wide * density));
    piece.height = Math.max(1, Math.round(tall * density));
    piece.style.cssText = `left:${x}px;top:${y}px;width:${wide}px;height:${tall}px;transform-origin:${-x}px ${-y}px`;
    piece
      .getContext("2d")
      ?.drawImage(canvas, x * density, y * density, piece.width, piece.height, 0, 0, piece.width, piece.height);
    cover.append(piece);
    return piece;
  };
  const cells = picture(width, height, frame.width - width, frame.height - height);
  const topStrip = strip(frame.width, height, "bottom", header.height);
  const columns = picture(width, 0, frame.width - width, height);
  const sideStrip = strip(width, frame.height, "right", header.width);
  const rows = picture(0, height, width, frame.height - height);
  const both = picture(0, 0, width, height);
  box.append(cover);
  return {
    move: (shift, factor) => {
      const x = shift.x + (focus.x - frame.left) * (1 - factor);
      const y = shift.y + (focus.y - frame.top) * (1 - factor);
      cells.style.transform = `translate(${x}px, ${y}px) scale(${factor})`;
      columns.style.transform = `translate(${x}px, 0) scale(${factor})`;
      rows.style.transform = `translate(0, ${y}px) scale(${factor})`;
      both.style.transform = `scale(${factor})`;
      topStrip.style.transform = `scale(1, ${factor})`;
      sideStrip.style.transform = `scale(${factor}, 1)`;
    },
    release: () => cover.remove(),
  };
};

export const zoomSheet = (
  box: HTMLElement,
  canvas: HTMLCanvasElement,
  viewer: Sheet,
  anchor: Anchor,
  within: Within,
  pinned: () => Pinned,
) =>
  stretch(
    box,
    viewer,
    within,
    () => {
      const { left, top, right, bottom } = canvas.getBoundingClientRect();
      const { x, y } = viewer.getViewportOffset();
      return { content: { x: [left - x, Infinity], y: [top - y, Infinity] }, view: { x: [left, right], y: [top, bottom] } };
    },
    (focus) => holdSheet(box, canvas, focus, pinned()),
    ({ scale, focus, shift, held }) => {
      anchor(inside(box, focus));
      viewer.setScale(scale);
      const { x, y } = viewer.getViewportOffset();
      void viewer.setViewportOffset({ x: x - shift.x, y: y - shift.y }).finally(held.release);
    },
  );
