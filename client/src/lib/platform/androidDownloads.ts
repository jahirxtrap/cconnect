import { followTransfer, type TransferState } from "./androidTransfers";
import type { AndroidDownloads } from "./window";

const followed = new Map<string, (state: TransferState) => void>();

window.__cconnectDownload = (state) => followed.get(state.id)?.(state);

export const trackAndroidDownload = (
  downloads: AndroidDownloads,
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
      downloads.cancel(id);
      stop(false);
    };
    const follow = followTransfer(onProgress, stop);
    followed.set(id, (state) => (state.status === "cancelled" ? stop(null) : follow(state)));
    signal.addEventListener("abort", abort);
  });
