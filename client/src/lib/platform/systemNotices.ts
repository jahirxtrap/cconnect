import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import type { Raised } from "$lib/services/notifier.svelte";
import { nativeWithdraw } from "./androidSocket";
import { isDesktop, isMobile, isTauri } from "./index";
import { onNativeCall, type NoticedChat } from "./nativeCalls";

const ACTED_EVENT = "notices-acted";

export interface SystemNotice {
  key: string;
  title: string;
  body: string;
  actions: { id: string; label: string }[];
  raised: Raised;
}

type OnActed = (key: string, action: string | null, raised?: Raised) => void;

const pages = new Map<string, Notification>();
let acted: OnActed = () => {};

const showOnPage = ({ key, title, body }: SystemNotice) => {
  pages.get(key)?.close();
  const page = new Notification(title, { body });
  page.onclick = () => {
    page.close();
    acted(key, null);
  };
  pages.set(key, page);
};

export const showSystemNotice = async (notice: SystemNotice) => {
  const { key, title, body, actions } = notice;
  if (isDesktop) await invoke("notice_show", { notice: { key, title, body, actions } });
  else if (isMobile) window.AndroidNotices?.postMessage(JSON.stringify(notice));
  else showOnPage(notice);
};

export const closeSystemNotice = async (key: string) => {
  if (isDesktop) await invoke("notice_close", { key });
  else if (isMobile) nativeWithdraw(key);
  else {
    pages.get(key)?.close();
    pages.delete(key);
  }
};

export const onSystemNotice = async (onActed: OnActed, onNoticedChat: (noticed: NoticedChat) => void) => {
  acted = onActed;
  if (!isTauri) return;
  if (isMobile) {
    onNativeCall("notice", (notice) => ("key" in notice ? acted(notice.key, notice.action, notice.raised) : onNoticedChat(notice)));
    return;
  }
  const take = async () => {
    for (const { key, action } of await invoke<{ key: string; action: string | null }[]>("notices_acted")) acted(key, action);
  };
  await listen(ACTED_EVENT, () => void take());
  await take();
};
