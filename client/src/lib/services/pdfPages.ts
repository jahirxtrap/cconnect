import { canvasPng, scaleIn, type Rendition } from "./imageSize";

export const loadPdfjs = async () => {
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.mjs", import.meta.url).href;
  return pdfjs;
};

const drawFirst = async (src: string, rendition: Rendition | null): Promise<Blob> => {
  const { getDocument } = await loadPdfjs();
  const task = getDocument({ url: src, disableAutoFetch: true, disableStream: true });
  try {
    const page = await (await task.promise).getPage(1);
    const { width, height } = page.getViewport({ scale: 1 });
    const viewport = page.getViewport({ scale: scaleIn(rendition, width, height) });
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(viewport.width);
    canvas.height = Math.round(viewport.height);
    await page.render({ canvas, viewport }).promise;
    return await canvasPng(canvas);
  } finally {
    void task.destroy();
  }
};

let turn: Promise<unknown> = Promise.resolve();

export const firstPage = (src: string, rendition: Rendition | null): Promise<Blob> => {
  const drawn = turn.then(() => drawFirst(src, rendition));
  turn = drawn.catch(() => undefined);
  return drawn;
};
