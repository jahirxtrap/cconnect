export interface PagePlace {
  at: number;
  total: number;
}

export interface PdfReady {
  id: string;
  base?: string;
}

export interface PdfRegion {
  page: number;
  full: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface NativePdf {
  file: string;
  region: (region: PdfRegion, generation: number) => string;
  focus: (generation: number) => void;
  close: () => void;
}

let presented: ((ready: boolean) => void) | null = null;

window.__cconnectPdfScreen = ({ ready }) => {
  presented?.(ready);
  presented = null;
};

export const pdfScreenAvailable = () => window.AndroidPdfScreen !== undefined;

export const presentPdfScreen = (
  url: string,
  background: string,
  onplace: (place: PagePlace) => void,
  onlink: (url: string) => void,
): Promise<boolean> =>
  new Promise((resolve) => {
    const native = window.AndroidPdfScreen;
    if (!native) {
      resolve(false);
      return;
    }
    presented = resolve;
    window.__cconnectPdfPlace = onplace;
    window.__cconnectPdfLink = (link) => onlink(link.url);
    native.present(url, background);
  });

export const pdfScreenLayer = (shape: object): Promise<boolean> =>
  Promise.resolve(window.AndroidPdfScreen?.layer(JSON.stringify(shape)) ?? false);

export const dismissPdfScreen = () => window.AndroidPdfScreen?.dismiss();

const waiting = new Map<string, (base: string | null) => void>();

window.__cconnectPdf = (ready) => {
  waiting.get(ready.id)?.(ready.base ?? null);
  waiting.delete(ready.id);
};

export const nativePdfAvailable = () => window.AndroidPdf !== undefined;

export const openNativePdf = (url: string): Promise<NativePdf> => {
  const pdf = window.AndroidPdf;
  if (!pdf) return Promise.reject(new Error("native pdf unavailable"));
  const id = pdf.open(url);
  return new Promise((resolve, reject) => {
    waiting.set(id, (base) => {
      if (base === null) {
        reject(new Error("native pdf failed"));
        return;
      }
      resolve({
        file: `${base}/file`,
        region: ({ page, full, x, y, width, height }, generation) =>
          `${base}/${page}?fw=${full}&x=${x}&y=${y}&w=${width}&h=${height}&g=${generation}`,
        focus: (generation) => pdf.focus(id, generation),
        close: () => pdf.close(id),
      });
    });
  });
};
