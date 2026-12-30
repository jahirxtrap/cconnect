import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { isDesktop, isMobile, isTauri } from "./index";

const ACTED_EVENT = "notices-acted";
const TAPPED = "tap";

export interface SystemNotice {
  key: string;
  title: string;
  body: string;
  actions: { id: string; label: string }[];
}

type OnActed = (key: string, action: string | null) => void;

const pages = new Map<string, Notification>();
const ids = new Map<string, number>();
let lastId = 0;
let acted: OnActed = () => {};

const idOf = (key: string): number => {
  if (!ids.has(key)) ids.set(key, ++lastId);
  return ids.get(key) ?? 0;
};

const keyOf = (id: number): string | undefined => [...ids].find(([, held]) => held === id)?.[0];

const showOnPhone = async ({ key, title, body, actions }: SystemNotice) => {
  const { registerActionTypes, sendNotification } = await import("@tauri-apps/plugin-notification");
  if (actions.length) {
    await registerActionTypes([{ id: key, actions: actions.map(({ id, label }) => ({ id, title: label })) }]).catch(() => undefined);
  }
  sendNotification({
    id: idOf(key),
    title,
    body,
    largeBody: body,
    icon: "ic_notification",
    ...(actions.length ? { actionTypeId: key } : {}),
  });
};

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
  if (isDesktop) await invoke("notice_show", { notice });
  else if (isMobile) await showOnPhone(notice);
  else showOnPage(notice);
};

export const closeSystemNotice = async (key: string) => {
  if (isDesktop) await invoke("notice_close", { key });
  else if (isMobile) {
    const { removeActive } = await import("@tauri-apps/plugin-notification");
    await removeActive([{ id: idOf(key) }]);
  } else {
    pages.get(key)?.close();
    pages.delete(key);
  }
};

export const onSystemNotice = async (onActed: OnActed) => {
  acted = onActed;
  if (!isTauri) return;
  if (isDesktop) {
    const take = async () => {
      for (const { key, action } of await invoke<{ key: string; action: string | null }[]>("notices_acted")) acted(key, action);
    };
    await listen(ACTED_EVENT, () => void take());
    await take();
    return;
  }
  const { onAction } = await import("@tauri-apps/plugin-notification");
  await onAction((performed) => {
    const { actionId, notification } = performed as unknown as { actionId: string; notification?: { id: number } };
    const key = notification && keyOf(notification.id);
    if (key) acted(key, actionId === TAPPED ? null : actionId);
  });
};
