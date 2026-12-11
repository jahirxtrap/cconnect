import { followTransfer, type TransferState } from "./androidTransfers";

interface AndroidInstallerBridge {
  start(url: string, notice: string): void;
  cancel(): void;
}

type InstallHook = { __cconnectInstall?: (state: TransferState) => void };

export const androidInstaller = (): AndroidInstallerBridge | undefined =>
  (window as unknown as { AndroidInstaller?: AndroidInstallerBridge }).AndroidInstaller;

export const trackAndroidInstall = (
  bridge: AndroidInstallerBridge,
  url: string,
  notice: string,
  onProgress: (value: number) => void,
) =>
  new Promise<boolean | null>((resolve) => {
    const hook = window as unknown as InstallHook;
    const stop = (result: boolean | null) => {
      hook.__cconnectInstall = undefined;
      resolve(result);
    };
    const follow = followTransfer(onProgress, stop);
    hook.__cconnectInstall = (state) => (state.status === "cancelled" ? stop(null) : follow(state));
    bridge.start(url, notice);
  });
