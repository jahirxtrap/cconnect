import type * as Contract from "$lib/contract/chatEvents";
import { joined } from "$lib/data/format";
import type { ModNotice } from "$lib/data/modModels";
import type { SessionInfo } from "$lib/data/models";
import { t } from "$lib/i18n/index.svelte";
import { isMobile, isTauri } from "$lib/platform";
import { companion } from "$lib/platform/companion.svelte";
import type { ChatState } from "$lib/screens/chat/state.svelte";
import { openableIn } from "./backend.svelte";
import { http } from "./http";

export type NotificationKind = "task_done" | "interaction";

export interface NotificationAction {
  label: string;
  requestId: string;
  optionId: string;
}

export const AWAITING_TITLES: Record<Contract.InteractionRequest["awaiting"], string> = {
  permission: "NOTIF_PERMISSION",
  question: "NOTIF_QUESTION",
  component: "NOTIF_COMPONENT",
};

const ACTION_TYPE = "interaction";
const MAX_ACTIONS = 3;

interface Booked {
  timer: ReturnType<typeof setTimeout>;
  source: string;
  untilBack: boolean;
}

const bookingKey = (source: string, key: string) => `${source}\n${key}`;

class Notifier {
  granted = $state(false);

  #foreground = true;
  #pending: ChatState | null = null;
  #activate: ((chat: ChatState) => void) | null = null;
  #reveal: ((session: SessionInfo, environmentId: string | null) => void) | null = null;
  #actions: NotificationAction[] = [];
  #booked = new Map<string, Booked>();
  #unkeyed = 0;

  start(
    onActivate: (chat: ChatState) => void,
    onReveal: (session: SessionInfo, environmentId: string | null) => void,
  ) {
    this.#activate = onActivate;
    this.#reveal = onReveal;
    const update = () => {
      this.#foreground = document.visibilityState === "visible" && document.hasFocus();
      if (this.#foreground) this.#dropUntilBack();
    };
    update();
    document.addEventListener("visibilitychange", update);
    window.addEventListener("focus", () => {
      update();
      void this.refresh();
    });
    window.addEventListener("blur", update);
    void this.requestPermission();
    void this.#listenForTaps();
  }

  async notify(
    title: string,
    body: string | null,
    source: ChatState | null = null,
    actions: NotificationAction[] = [],
  ) {
    if (this.#foreground || companion.focused) return;
    if (source && !openableIn(source.environment, source.projectKey)) return;
    if (companion.takes({ title, body, sessionId: source?.sessionId ?? null }) || !this.granted) return;
    this.#pending = source;
    if (isTauri) {
      const { registerActionTypes, sendNotification } = await import("@tauri-apps/plugin-notification");
      this.#actions = actions.slice(0, MAX_ACTIONS);
      if (isMobile && this.#actions.length) {
        await registerActionTypes([
          {
            id: ACTION_TYPE,
            actions: this.#actions.map((action, index) => ({ id: String(index), title: action.label })),
          },
        ]).catch(() => undefined);
      }
      sendNotification({
        title,
        body: body ?? undefined,
        ...(isMobile ? { icon: "ic_notification" } : {}),
        ...(isMobile && this.#actions.length ? { actionTypeId: ACTION_TYPE } : {}),
      });
      return;
    }
    const notification = new Notification(title, { body: body ?? undefined });
    notification.onclick = () => {
      notification.close();
      this.#open();
    };
  }

  book(notice: ModNotice, source: ChatState, inApp: (title: string, text: string) => void) {
    const id = bookingKey(notice.source, notice.key ?? `#${++this.#unkeyed}`);
    this.#drop(id);
    const title = joined(t("NOTIF_MOD", notice.plugin ?? notice.source), notice.title !== notice.plugin && notice.title);
    const raise = () => {
      this.#booked.delete(id);
      if (this.#foreground) inApp(title, notice.text);
      else void this.notify(title, notice.text, source);
    };
    const due = notice.at ?? (notice.delayMs !== null ? Date.now() + notice.delayMs : null);
    if (due === null || due <= Date.now()) {
      raise();
      return;
    }
    this.#booked.set(id, { timer: setTimeout(raise, due - Date.now()), source: notice.source, untilBack: notice.untilBack });
  }

  cancel(source: string, key: string | null) {
    if (key !== null) {
      this.#drop(bookingKey(source, key));
      return;
    }
    for (const [id, booked] of this.#booked) if (booked.source === source) this.#drop(id);
  }

  #drop(id: string) {
    const booked = this.#booked.get(id);
    if (!booked) return;
    clearTimeout(booked.timer);
    this.#booked.delete(id);
  }

  #dropUntilBack() {
    for (const [id, booked] of this.#booked) if (booked.untilBack) this.#drop(id);
  }

  async refresh() {
    if (isTauri) {
      const { isPermissionGranted } = await import("@tauri-apps/plugin-notification");
      this.granted = await isPermissionGranted();
      return;
    }
    if ("Notification" in window) this.granted = Notification.permission === "granted";
  }

  async requestPermission() {
    if (isTauri) {
      const { isPermissionGranted, requestPermission } = await import("@tauri-apps/plugin-notification");
      this.granted = (await isPermissionGranted()) || (await requestPermission()) === "granted";
      return;
    }
    if (!("Notification" in window)) return;
    if (Notification.permission === "granted") this.granted = true;
    else if (Notification.permission !== "denied") this.granted = (await Notification.requestPermission()) === "granted";
  }

  #open() {
    const chat = this.#pending;
    this.#pending = null;
    if (chat?.sessionId && !chat.agent && companion.open(chat.sessionId)) return;
    void this.#focusWindow();
    if (chat !== null) this.activate(chat);
  }

  activate(chat: ChatState) {
    this.#activate?.(chat);
  }

  reveal(session: SessionInfo, environmentId: string | null) {
    this.#reveal?.(session, environmentId);
  }

  async #listenForTaps() {
    if (!isTauri) return;
    const { onAction } = await import("@tauri-apps/plugin-notification");
    try {
      await onAction((notification) => {
        const actionId = (notification as { actionId?: string }).actionId;
        const chosen = actionId === undefined ? undefined : this.#actions[Number(actionId)];
        if (chosen) {
          this.#actions = [];
          void http.post("/chat/interaction", { id: chosen.requestId, option_id: chosen.optionId });
        }
        this.#open();
      });
    } catch {
      return;
    }
  }

  async #focusWindow() {
    if (!isTauri) {
      window.focus();
      return;
    }
    const { getCurrentWindow } = await import("@tauri-apps/api/window");
    const current = getCurrentWindow();
    await current.show();
    await current.unminimize();
    await current.setFocus();
  }
}

export const notifier = new Notifier();
