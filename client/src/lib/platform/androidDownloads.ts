import { followTransfer, type TransferState } from "./androidTransfers";

export interface AndroidDownloadsBridge {
  enqueue: (url: string, filename: string, headersJson: string) => string;
  cancel: (id: string) => void;
  saveAs: (url: string, filename: string, headersJson: string) => string;
  pickFolder: () => string;
  saveInto: (folder: string, url: string, filename: string, headersJson: string) => string;
  forgetFolder: (folder: string) => void;
  share: (url: string, filename: string, headersJson: string) => string;
  open: (url: string, filename: string, headersJson: string) => string;
  openSaved: (id: string) => boolean;
  saveData: (filename: string, base64: string) => string;
  saveDataAs: (filename: string, base64: string) => string;
  shareData: (filename: string, base64: string) => void;
  shareText?: (text: string) => void;
  openData: (filename: string, base64: string) => void;
  copyImage?: (base64: string) => boolean;
}

const followed = new Map<string, (state: TransferState) => void>();

(window as unknown as { __cconnectDownload?: (state: TransferState & { id: string }) => void }).__cconnectDownload = (
  state,
) => followed.get(state.id)?.(state);

export const androidDownloads = (): AndroidDownloadsBridge | undefined =>
  (window as unknown as { AndroidDownloads?: AndroidDownloadsBridge }).AndroidDownloads;

export const trackAndroidDownload = (
  bridge: AndroidDownloadsBridge,
  id: string,
  onProgress: (value: number) => void,
  signal: AbortSignal,
) =>
  new Promise<boolean | null>((resolve) => {
    const stop = (result: boolean | null) => {
      followed.delete(id);
      signal.removeEventListener("abort", abort);
      resolve(result);
    };
    const abort = () => {
      bridge.cancel(id);
      stop(false);
    };
    const follow = followTransfer(onProgress, stop);
    followed.set(id, (state) => (state.status === "cancelled" ? stop(null) : follow(state)));
    signal.addEventListener("abort", abort);
  });
