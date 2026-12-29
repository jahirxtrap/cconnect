import { isDesktop } from "$lib/platform";
import { onNativeCall } from "./nativeCalls";

const OPENED_EVENT = "opened-links";

const openedOnDesktop = async (handle: (link: string) => void) => {
  const [{ invoke }, { listen }] = await Promise.all([import("@tauri-apps/api/core"), import("@tauri-apps/api/event")]);
  const take = async () => (await invoke<string[]>("opened_links")).forEach(handle);
  await listen(OPENED_EVENT, () => void take());
  await take();
};

export const listenOpenedLinks = (handle: (link: string) => void) => {
  onNativeCall("link", handle);
  if (isDesktop) void openedOnDesktop(handle);
};
