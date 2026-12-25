import { devicePixelRatio } from "svelte/reactivity/window";
import { needsRendering } from "$lib/data/mediaFormats";
import { servedPath, withQuery } from "$lib/data/url";

const VECTOR_TYPE = "image/svg+xml";
const JPEG_TYPE = "image/jpeg";
const LOSSLESS_TYPE = "image/png";
const JPEG_QUALITY = 0.85;
const COVER_PARAM = "size";
const FIT_PARAM = "fit";
const VIEW_PARAM = "view";
const SCALED_PARAM = new RegExp(`[?&](${COVER_PARAM}|${FIT_PARAM})=(\\d+)`);
const RENDITION_PARAM = new RegExp(`([?&])(?:${COVER_PARAM}|${FIT_PARAM}|${VIEW_PARAM})=\\d+(&?)`);
export type ScaledSide = "short" | "long";

export interface Rendition {
  limit: number;
  side: ScaledSide;
}

export const devicePixels = (css: number) => Math.ceil(css * (devicePixelRatio.current ?? 1));

export const sizedImage = (url: string, pixels: number) => withQuery(url, COVER_PARAM, pixels);

export const fittedImage = (url: string, pixels: number) => withQuery(url, FIT_PARAM, pixels);

export const originalImage = (url: string) =>
  url.replace(RENDITION_PARAM, (_match, lead: string, tail: string) => (tail ? lead : ""));

export const renditionOf = (url: string): Rendition | null => {
  const found = SCALED_PARAM.exec(url);
  return found ? { limit: Number(found[2]), side: found[1] === COVER_PARAM ? "short" : "long" } : null;
};

/** The address of a served picture in a format the webview draws. */
export const drawableImage = (url: string) =>
  RENDITION_PARAM.test(url) || !needsRendering(servedPath(url)) ? url : withQuery(url, VIEW_PARAM, 1);

const sideIn = (side: ScaledSide, width: number, height: number) =>
  side === "short" ? Math.min(width, height) : Math.max(width, height);

export const reducedIn = (rendition: Rendition | null, width: number, height: number) =>
  rendition !== null && sideIn(rendition.side, width, height) === rendition.limit;

export const fitsIn = (rendition: Rendition | null, width: number, height: number) =>
  rendition === null || sideIn(rendition.side, width, height) <= rendition.limit;

export const coversIn = (rendition: Rendition | null, width: number, height: number) =>
  rendition !== null && sideIn(rendition.side, width, height) >= rendition.limit;

export const scaleIn = (rendition: Rendition | null, width: number, height: number) =>
  rendition === null ? 1 : rendition.limit / sideIn(rendition.side, width, height);

export const isVector = (file: Blob) => file.type === VECTOR_TYPE;

export const vectorBlob = (source: string) => new Blob([source], { type: VECTOR_TYPE });

export const screenPixels = (bleed: number) =>
  devicePixels(Math.max(window.screen.width, window.screen.height) + bleed * 2);

const VIEW_BOX_SIZE = 4;

export const canvasPng = (canvas: HTMLCanvasElement): Promise<Blob> =>
  new Promise((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error(LOSSLESS_TYPE))), LOSSLESS_TYPE),
  );

const encoded = (canvas: HTMLCanvasElement, type: string, fallback: Blob): Promise<Blob> =>
  new Promise((resolve) => canvas.toBlob((blob) => resolve(blob ?? fallback), type, JPEG_QUALITY));

const canvasOf = (image: CanvasImageSource, width: number, height: number): HTMLCanvasElement => {
  const canvas = document.createElement("canvas");
  canvas.width = Math.ceil(width);
  canvas.height = Math.ceil(height);
  canvas.getContext("2d")?.drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas;
};

export const drawnImage = async (
  file: Blob,
  size: (image: HTMLImageElement) => [number, number],
): Promise<HTMLCanvasElement> => {
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    return canvasOf(image, ...size(image));
  } finally {
    URL.revokeObjectURL(url);
  }
};

export const pngOf = async (image: Blob): Promise<Blob> =>
  image.type === LOSSLESS_TYPE
    ? image
    : canvasPng(await drawnImage(image, (decoded) => [decoded.naturalWidth, decoded.naturalHeight]));

const vectorSize = (root: Element): [number, number] | null => {
  const absolute = (name: string) => {
    const value = root.getAttribute(name);
    return value && !value.includes("%") ? parseFloat(value) : Number.NaN;
  };
  const width = absolute("width");
  const height = absolute("height");
  if (width > 0 && height > 0) return [width, height];
  const box = root.getAttribute("viewBox")?.trim().split(/[\s,]+/).map(Number) ?? [];
  return box.length === VIEW_BOX_SIZE && box[2] > 0 && box[3] > 0 ? [box[2], box[3]] : null;
};

const vectorStill = async (file: Blob, limit: number, side: ScaledSide, type: string | undefined): Promise<Blob> => {
  const svg = new DOMParser().parseFromString(await file.text(), VECTOR_TYPE);
  const root = svg.documentElement;
  const size = root.localName === "svg" ? vectorSize(root) : null;
  if (!size) return file;
  const [width, height] = size;
  const scale = limit / sideIn(side, width, height);
  const target: [number, number] = [Math.ceil(width * scale), Math.ceil(height * scale)];
  if (!root.hasAttribute("viewBox")) root.setAttribute("viewBox", `0 0 ${width} ${height}`);
  root.setAttribute("width", String(target[0]));
  root.setAttribute("height", String(target[1]));
  const canvas = await drawnImage(vectorBlob(new XMLSerializer().serializeToString(svg)), () => target);
  return encoded(canvas, type ?? LOSSLESS_TYPE, file);
};

export const scaledImage = async (file: Blob, limit: number, side: ScaledSide = "short", type?: string): Promise<Blob> => {
  if (isVector(file)) return vectorStill(file, limit, side, type).catch(() => file);
  const bitmap = await createImageBitmap(file).catch(() => null);
  if (!bitmap) return file;
  const measured = sideIn(side, bitmap.width, bitmap.height);
  if (measured <= limit && !type) {
    bitmap.close();
    return file;
  }
  const scale = Math.min(1, limit / measured);
  const canvas = canvasOf(bitmap, bitmap.width * scale, bitmap.height * scale);
  bitmap.close();
  return encoded(canvas, type ?? (file.type === JPEG_TYPE ? JPEG_TYPE : LOSSLESS_TYPE), file);
};

export const scaledUrl = (file: Blob, pixels: number | null, ready: (url: string) => void) => {
  let made: string | null = null;
  let cancelled = false;
  void (pixels ? scaledImage(file, pixels) : Promise.resolve(file)).then((blob) => {
    if (cancelled) return;
    made = URL.createObjectURL(blob);
    ready(made);
  });
  return () => {
    cancelled = true;
    if (made) URL.revokeObjectURL(made);
  };
};
