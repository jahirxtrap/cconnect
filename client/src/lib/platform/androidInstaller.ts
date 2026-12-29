import type { AndroidInstaller } from "./window";

export type InstallOutcome = "ready" | "done" | "failed" | "cancelled";

export interface InstallState {
  status: "active" | InstallOutcome;
  bytes: number;
  total: number;
}

export const trackAndroidInstall = (
  installer: AndroidInstaller,
  url: string,
  version: string,
  notice: string,
  channel: string,
  onProgress: (value: number) => void,
) =>
  new Promise<InstallOutcome>((resolve) => {
    window.__cconnectInstall = (state) => {
      if (state.total > 0) onProgress(Math.min(1, state.bytes / state.total));
      if (state.status === "active") return;
      delete window.__cconnectInstall;
      resolve(state.status);
    };
    installer.start(url, version, notice, channel);
  });
