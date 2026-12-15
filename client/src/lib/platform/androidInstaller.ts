interface AndroidInstallerBridge {
  start(url: string, version: string, notice: string, channel: string): void;
  ready(version: string): boolean;
  cancel(): void;
}

export type InstallOutcome = "ready" | "done" | "failed" | "cancelled";

interface InstallState {
  status: "active" | InstallOutcome;
  bytes: number;
  total: number;
}

type InstallHook = { __cconnectInstall?: (state: InstallState) => void };

export const androidInstaller = (): AndroidInstallerBridge | undefined =>
  (window as unknown as { AndroidInstaller?: AndroidInstallerBridge }).AndroidInstaller;

export const trackAndroidInstall = (
  bridge: AndroidInstallerBridge,
  url: string,
  version: string,
  notice: string,
  channel: string,
  onProgress: (value: number) => void,
) =>
  new Promise<InstallOutcome>((resolve) => {
    const hook = window as unknown as InstallHook;
    hook.__cconnectInstall = (state) => {
      if (state.total > 0) onProgress(Math.min(1, state.bytes / state.total));
      if (state.status === "active") return;
      hook.__cconnectInstall = undefined;
      resolve(state.status);
    };
    bridge.start(url, version, notice, channel);
  });
