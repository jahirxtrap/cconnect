import { domToCanvas } from "modern-screenshot";
import { selectableElement, userSelectOf } from "$lib/platform/selection";
import { store } from "$lib/platform/storage";
import { canvasPng } from "$lib/services/imageSize";

export interface CaptureLook {
  frame: boolean;
  background: boolean;
  lineNumbers: boolean;
}

interface Point {
  x: number;
  y: number;
}

interface CaptureRequest {
  id: number;
  content: DocumentFragment;
  host: Element;
  art: HTMLElement | null;
  card: HTMLElement | null;
  at: Point;
  title: string;
  lang: string | null;
  width: number;
  code: boolean;
}

interface CaptureContent {
  canvas: HTMLCanvasElement;
  scale: number;
  bar: number;
  color: string;
}

interface CaptureBackdrop {
  canvas: HTMLCanvasElement;
  scale: number;
  frame: DOMRect;
  area: DOMRect;
}

const LOOK_KEY = "capture.options";
const PLAIN: CaptureLook = { frame: false, background: false, lineNumbers: false };
const MIN_SCALE = 2;
const MAX_SIDE = 16_384;
const MAX_PIXELS = 16_777_216;
const MAX_WIDTH = 1200;
const PADDING = 16;
const BACKGROUND = "--c-background";
const VEIL_BAND = "[data-veil-band]";
const MARK = "data-capture-mark";
const LINE = "data-capture-line";
const LANG = "data-capture-lang";
const SKIP = "data-capture-skip";
const MESSAGE = "[data-mid]";
const CODE_BLOCK = "[data-code-block]";
const MARKED = `${CODE_BLOCK}, table`;
const DROPPED = `video, audio, iframe, [${SKIP}]`;
const STRUCTURE = "br, hr, table, thead, tbody, tr, td, th";
const WIDE = "table";

const elementOf = (node: Node): Element | null => (node instanceof Element ? node : node.parentElement);

const markUnselectable = (scope: Element, range: Range | null): Element[] => {
  const inside = [...scope.querySelectorAll("*")].filter((element) => range === null || range.intersectsNode(element));
  const selectable = new Map<Element, boolean>();
  const parentSelectable = scope.parentElement ? selectableElement(scope.parentElement) : true;
  for (const element of [scope, ...inside]) {
    const value = userSelectOf(element);
    const parent = element.parentElement && selectable.has(element.parentElement) ? selectable.get(element.parentElement)! : parentSelectable;
    selectable.set(element, value === "auto" ? parent : value !== "none");
  }
  const holds = new Set<Element>();
  for (const element of [...inside].reverse()) {
    const ownText = [...element.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && node.textContent?.trim());
    if ((selectable.get(element) && ownText) || [...element.children].some((child) => holds.has(child))) holds.add(element);
  }
  const marked = inside.filter((element) => !holds.has(element) && !element.matches(STRUCTURE));
  for (const element of marked) element.setAttribute(SKIP, "");
  return marked;
};

const unmark = (marked: Element[]) => {
  for (const element of marked) element.removeAttribute(SKIP);
};

const dropEmptyRows = (content: ParentNode) => {
  for (const row of content.querySelectorAll(MESSAGE)) if (!row.textContent?.trim()) row.remove();
};

const breaksBefore = (pre: Element, node: Node, offset: number): number => {
  const before = document.createRange();
  before.setStart(pre, 0);
  before.setEnd(node, offset);
  const part = before.cloneContents();
  return part.querySelectorAll("br").length + ((part.textContent ?? "").match(/\n/g)?.length ?? 0);
};

const lineAt = (number: number): HTMLElement => {
  const line = document.createElement("span");
  line.setAttribute(LINE, String(number));
  line.style.display = "block";
  return line;
};

const linesOf = (code: Element): HTMLElement[] => {
  const lines: HTMLElement[] = [];
  if (code.querySelector("br")) {
    lines.push(lineAt(1));
    for (const child of code.childNodes) {
      if (child instanceof HTMLBRElement) lines.push(lineAt(lines.length + 1));
      else lines[lines.length - 1].append(child.cloneNode(true));
    }
  } else {
    for (const text of (code.textContent ?? "").split("\n")) {
      const line = lineAt(lines.length + 1);
      line.append(text);
      lines.push(line);
    }
  }
  for (const line of lines) if (!line.textContent) line.append(" ");
  return lines;
};

const rebuildCode = (clone: Element, original: Element, range: Range | null) => {
  const pre = original.querySelector("pre");
  const code = pre?.querySelector("code") ?? pre;
  const target = clone.querySelector("pre");
  if (!pre || !code || !target) return;
  const lines = linesOf(code);
  const starts = range !== null && pre.contains(range.startContainer);
  const ends = range !== null && pre.contains(range.endContainer);
  const first = starts ? breaksBefore(pre, range.startContainer, range.startOffset) : 0;
  const last = ends ? breaksBefore(pre, range.endContainer, range.endOffset) : lines.length - 1;
  target.replaceChildren(...lines.slice(first, Math.max(first, last) + 1));
  const head = original.firstElementChild;
  clone.setAttribute(LANG, head !== pre ? (head?.textContent?.trim() ?? "") : "");
  target.className = "px-2.5 py-2 font-mono text-body-sm";
  target.style.whiteSpace = "pre";
};

const completeTable = (clone: Element, original: Element) => {
  const table = clone as HTMLTableElement;
  table.style.display = "table";
  table.style.overflow = "visible";
  const head = original.querySelector("thead");
  if (head && !table.querySelector("thead")) table.prepend(head.cloneNode(true));
};

const markIn = (scope: Element, range: Range | null): Element[] => {
  const marked = [...(scope.closest(MARKED) ? [scope.closest(MARKED)!] : []), ...scope.querySelectorAll(MARKED)].filter(
    (element) => range === null || range.intersectsNode(element),
  );
  marked.forEach((element, index) => element.setAttribute(MARK, String(index)));
  return marked;
};

const settle = (content: ParentNode, marked: Element[], range: Range | null) => {
  marked.forEach((element) => element.removeAttribute(MARK));
  for (const clone of content.querySelectorAll(`[${MARK}]`)) {
    const original = marked[Number(clone.getAttribute(MARK))];
    clone.removeAttribute(MARK);
    if (!original) continue;
    if (original.matches(CODE_BLOCK)) rebuildCode(clone, original, range);
    else completeTable(clone, original);
  }
  for (const dropped of content.querySelectorAll(DROPPED)) dropped.remove();
};

const fragmentOf = (nodes: Node[]): DocumentFragment => {
  const fragment = document.createDocumentFragment();
  fragment.append(...nodes);
  return fragment;
};

const selectionContent = (range: Range): DocumentFragment | null => {
  const root = elementOf(range.commonAncestorContainer);
  if (!root) return null;
  const message = root.closest(MESSAGE);
  const marked = markIn(message ?? root, range);
  const hidden = markUnselectable(message ?? root, range);
  let wrapped: Node;
  try {
    wrapped = range.cloneContents();
  } finally {
    unmark(hidden);
  }
  if (message) {
    for (let node: Element | null = root; node; node = node.parentElement) {
      const shell = node.cloneNode(false);
      shell.appendChild(wrapped);
      wrapped = shell;
      if (node === message) break;
    }
  }
  const content = wrapped instanceof DocumentFragment ? wrapped : fragmentOf([wrapped]);
  settle(content, marked, range);
  dropEmptyRows(content);
  return content;
};

const rowContent = (row: Element): DocumentFragment => {
  const marked = markIn(row, null);
  const hidden = markUnselectable(row, null);
  let content: DocumentFragment;
  try {
    content = fragmentOf([row.cloneNode(true)]);
  } finally {
    unmark(hidden);
  }
  settle(content, marked, null);
  return content;
};

const hostOf = (node: Node): Element => elementOf(node)?.closest("[data-art-host]") ?? document.body;

const rowOf = (node: Node): Element | null =>
  elementOf(node)?.closest(MESSAGE) ?? elementOf(node)?.querySelector(MESSAGE) ?? null;

const insetOf = (row: Element) => parseFloat(getComputedStyle(row).getPropertyValue("--page-inset")) || 0;

const scaleFor = (width: number, height: number) =>
  Math.min(
    Math.max(MIN_SCALE, devicePixelRatio),
    MAX_SIDE / Math.max(width, height),
    Math.sqrt(MAX_PIXELS / (width * height)),
  );

const numbered = (body: HTMLElement) => {
  const lines = [...body.querySelectorAll<HTMLElement>(`[${LINE}]`)];
  const digits = String(Math.max(...lines.map((line) => Number(line.getAttribute(LINE))), 1)).length;
  for (const line of lines) {
    const number = document.createElement("span");
    number.textContent = line.getAttribute(LINE);
    number.className = "text-faint";
    number.style.cssText = `position:absolute;left:0;width:${digits}ch;text-align:right`;
    line.style.position = "relative";
    line.style.paddingLeft = `calc(${digits}ch + 1.25rem)`;
    line.prepend(number);
  }
};

const frameBar = (title: string): HTMLElement => {
  const bar = document.createElement("div");
  bar.className = "flex h-8 items-center gap-1.5 px-3";
  for (const tone of ["bg-red", "bg-orange", "bg-green"]) {
    const dot = document.createElement("span");
    dot.className = `size-2.5 rounded-full ${tone}`;
    bar.append(dot);
  }
  const label = document.createElement("span");
  label.className = "flex-1 truncate pr-12 text-center text-caption text-faint";
  label.textContent = title;
  bar.append(label);
  return bar;
};

const iconOnly = (node: Node) => node instanceof HTMLButtonElement && !node.textContent?.trim();

const trimEdges = (body: HTMLElement) => {
  const spaced = [...body.querySelectorAll<HTMLElement>("[style*='padding-top'], [style*='padding-bottom']")];
  const first = spaced.find((element) => element.style.paddingTop);
  const last = spaced.findLast((element) => element.style.paddingBottom);
  if (first) first.style.paddingTop = "0";
  if (last) last.style.paddingBottom = "0";
};

const scrolls = (value: string) => value === "auto" || value === "scroll";

const unroll = (body: HTMLElement) => {
  for (const element of body.querySelectorAll<HTMLElement>("*")) {
    const { overflowX, overflowY } = getComputedStyle(element);
    if (!scrolls(overflowX) && !scrolls(overflowY)) continue;
    element.style.overflow = "visible";
    element.style.maxHeight = "none";
  }
};

const overflowOf = (body: HTMLElement) => {
  const edge = body.getBoundingClientRect().left + body.clientWidth - PADDING;
  return Math.max(
    body.scrollWidth - body.clientWidth,
    ...[...body.querySelectorAll<HTMLElement>(WIDE)].map(
      (element) => element.getBoundingClientRect().left + element.scrollWidth - edge,
    ),
  );
};

const fit = (body: HTMLElement) => {
  unroll(body);
  for (const pre of body.querySelectorAll<HTMLElement>("pre")) {
    pre.style.whiteSpace = "pre-wrap";
    pre.style.overflowWrap = "anywhere";
  }
  const overflow = overflowOf(body);
  if (overflow <= 0) return;
  body.style.width = `${Math.max(body.offsetWidth, Math.min(body.offsetWidth + overflow, MAX_WIDTH))}px`;
  if (overflowOf(body) <= 0) return;
  for (const cell of body.querySelectorAll<HTMLElement>("td, th")) {
    cell.style.whiteSpace = "normal";
    cell.style.overflowWrap = "anywhere";
  }
};

const renderContent = async (request: CaptureRequest, lineNumbers: boolean): Promise<CaptureContent> => {
  const stage = document.createElement("div");
  stage.style.cssText = "position:fixed;left:-100000px;top:0";
  const card = document.createElement("div");
  card.className = "text-on-background";
  const bar = frameBar(request.lang ?? request.title);
  const body = document.createElement("div");
  body.style.cssText = `--page-inset:0px;padding:0 ${PADDING}px ${PADDING}px;width:${request.width + 2 * PADDING}px`;
  body.append(request.content.cloneNode(true));
  trimEdges(body);
  if (lineNumbers) numbered(body);
  card.append(bar, body);
  stage.append(card);
  request.host.append(stage);
  try {
    fit(body);
    const style = getComputedStyle(card);
    const { width, height } = card.getBoundingClientRect();
    const scale = scaleFor(width, height);
    const shape = {
      bar: bar.getBoundingClientRect().height,
      color: style.getPropertyValue(BACKGROUND).trim(),
    };
    const canvas = await domToCanvas(card, { scale, filter: (node) => !iconOnly(node) });
    return { canvas, scale, ...shape };
  } finally {
    stage.remove();
  }
};

const renderBackdrop = async (art: HTMLElement, card: HTMLElement | null): Promise<CaptureBackdrop> => {
  const frame = art.getBoundingClientRect();
  const scale = scaleFor(frame.width, frame.height);
  const canvas = await domToCanvas(art, {
    scale,
    backgroundColor: getComputedStyle(art).getPropertyValue(BACKGROUND).trim() || null,
    style: { position: "static" },
  });
  const band = card?.querySelector<HTMLElement>(VEIL_BAND);
  if (band) {
    const area = band.getBoundingClientRect();
    const veil = await domToCanvas(band, { scale, style: { position: "static" } });
    canvas.getContext("2d")?.drawImage(veil, (area.left - frame.left) * scale, (area.top - frame.top) * scale);
  }
  return { canvas, scale, frame, area: card?.getBoundingClientRect() ?? frame };
};

let backdropCache: { key: string; backdrop: Promise<CaptureBackdrop> } | null = null;

const placeOf = (element: HTMLElement | null | undefined) => {
  if (!element) return "";
  const { left, top, width, height } = element.getBoundingClientRect();
  return `${left},${top},${width}x${height}`;
};

const signatureOf = (element: HTMLElement | null | undefined) => `${placeOf(element)}|${element?.outerHTML ?? ""}`;

const backdropOf = (art: HTMLElement, card: HTMLElement | null): Promise<CaptureBackdrop> => {
  const band = card?.querySelector<HTMLElement>(VEIL_BAND);
  const key = `${devicePixelRatio}|${signatureOf(art)}|${placeOf(card)}|${signatureOf(band)}`;
  if (backdropCache?.key !== key) backdropCache = { key, backdrop: renderBackdrop(art, card) };
  return backdropCache.backdrop;
};

const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), Math.max(low, high));

const paintBackdrop = (
  context: CanvasRenderingContext2D,
  backdrop: CaptureBackdrop,
  at: Point,
  width: number,
  height: number,
  scale: number,
) => {
  const { frame, area } = backdrop;
  const wide = width / scale;
  const tall = height / scale;
  const zoom = Math.max(1, wide / area.width, tall / area.height);
  const regionWide = wide / zoom;
  const regionTall = tall / zoom;
  const x = clamp(at.x, area.left, area.right - regionWide) - frame.left;
  const y = clamp(at.y, area.top, area.bottom - regionTall) - frame.top;
  context.drawImage(
    backdrop.canvas,
    x * backdrop.scale,
    y * backdrop.scale,
    regionWide * backdrop.scale,
    regionTall * backdrop.scale,
    0,
    0,
    width,
    height,
  );
};

const compose = (
  request: CaptureRequest,
  content: CaptureContent,
  backdrop: CaptureBackdrop | null,
  look: CaptureLook,
): HTMLCanvasElement => {
  const { canvas: source, scale } = content;
  const bar = Math.round(content.bar * scale);
  const top = look.frame ? bar : Math.round(PADDING * scale);
  const width = source.width;
  const body = source.height - bar;
  const height = top + body;
  const result = document.createElement("canvas");
  result.width = width;
  result.height = height;
  result.style.width = `${width / scale}px`;
  const context = result.getContext("2d");
  if (!context) throw new Error("canvas");
  if (backdrop) {
    const at = { x: request.at.x - PADDING, y: request.at.y - top / scale };
    paintBackdrop(context, backdrop, at, width, height, scale);
  } else {
    context.fillStyle = content.color;
    context.fillRect(0, 0, width, height);
  }
  if (look.frame) context.drawImage(source, 0, 0, width, bar, 0, 0, width, bar);
  context.drawImage(source, 0, bar, width, body, 0, top, width, body);
  return result;
};

class Capture {
  current = $state.raw<CaptureRequest | null>(null);
  look = $state<CaptureLook>(store.get<CaptureLook>(LOOK_KEY, PLAIN));
  image = $state.raw<HTMLCanvasElement | null>(null);
  failed = $state(false);
  #next = 0;
  #turn = 0;
  #contents = new Map<boolean, Promise<CaptureContent>>();
  #blob: Promise<Blob> | null = null;

  openSelection(range: Range, title: string): boolean {
    const content = selectionContent(range);
    if (!content) return false;
    this.#open(content, range.commonAncestorContainer, title, range.getBoundingClientRect().top);
    return true;
  }

  openRow(row: Element, title: string) {
    this.#open(rowContent(row), row, title, row.getBoundingClientRect().top);
  }

  #open(content: DocumentFragment, source: Node, title: string, top: number) {
    const blocks = [...content.querySelectorAll(`[${LANG}]`)];
    const rest = content.cloneNode(true) as DocumentFragment;
    for (const block of rest.querySelectorAll(`[${LANG}]`)) block.remove();
    const onlyCode = blocks.length === 1 && !rest.textContent?.trim() && !rest.querySelector("img, table");
    const host = hostOf(source);
    const row = rowOf(source);
    const box = row?.getBoundingClientRect();
    const inset = row ? insetOf(row) : 0;
    this.#contents.clear();
    this.#blob = null;
    this.image = null;
    this.failed = false;
    this.current = {
      id: ++this.#next,
      content,
      host,
      art: host.querySelector<HTMLElement>(":scope > [data-window-art]"),
      card: elementOf(source)?.closest<HTMLElement>("[data-veil-card]") ?? null,
      at: { x: (box?.left ?? 0) + inset, y: top },
      title,
      lang: (onlyCode && blocks[0].getAttribute(LANG)) || null,
      width: box ? box.width - 2 * inset : 640,
      code: blocks.length > 0,
    };
    void this.#draw();
  }

  setLook(patch: Partial<CaptureLook>) {
    this.look = { ...this.look, ...patch };
    store.set(LOOK_KEY, this.look);
    void this.#draw();
  }

  blob(): Promise<Blob> {
    const image = this.image;
    if (!image) return Promise.reject(new Error("capture"));
    this.#blob ??= canvasPng(image);
    return this.#blob;
  }

  close() {
    this.#turn++;
    this.#contents.clear();
    this.#blob = null;
    this.image = null;
    this.current = null;
  }

  async #draw() {
    const request = this.current;
    if (!request) return;
    const look = { ...this.look };
    const turn = ++this.#turn;
    try {
      const content = await this.#content(request, look.lineNumbers && request.code);
      const backdrop = look.background && request.art ? await backdropOf(request.art, request.card) : null;
      if (turn !== this.#turn) return;
      this.#blob = null;
      this.failed = false;
      this.image = compose(request, content, backdrop, look);
    } catch {
      if (turn === this.#turn) this.failed = true;
    }
  }

  #content(request: CaptureRequest, lineNumbers: boolean): Promise<CaptureContent> {
    const known = this.#contents.get(lineNumbers);
    if (known) return known;
    const made = renderContent(request, lineNumbers);
    this.#contents.set(lineNumbers, made);
    return made;
  }
}

export const capture = new Capture();
