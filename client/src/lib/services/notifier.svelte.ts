import type * as Contract from "$lib/contract/chatEvents";
import { joined } from "$lib/data/format";
import type { ModNotice } from "$lib/data/modModels";
import { parseSession, sessionInfo, type SessionInfo } from "$lib/data/models";
import { settings } from "$lib/data/settings.svelte";
import { t } from "$lib/i18n/index.svelte";
import { inFront, isDesktop, isTauri } from "$lib/platform";
import { nativeAnswered, nativeWithdraw } from "$lib/platform/androidSocket";
import { showBadge } from "$lib/platform/badge";
import { companion, inCharge } from "$lib/platform/companion.svelte";
import type { NoticedChat } from "$lib/platform/nativeCalls";
import { store } from "$lib/platform/storage";
import { closeSystemNotice, onSystemNotice, showSystemNotice } from "$lib/platform/systemNotices";
import type { ChatState } from "$lib/screens/chat/state.svelte";
import { floatNotice } from "$lib/ui/floatNotice.svelte";
import { backend, openableIn, servedBy } from "./backend.svelte";
import { createHttp } from "./http";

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

const MAX_ACTIONS = 3;
const APP = "app";
const RAISED_KEY = "cconnect.raised";
const LEFT_KEY = "raised";

interface LookedChat {
  tabId: string;
  sessionId: string | null;
}

interface Place {
  tabId: string | null;
  session: SessionInfo | null;
  environmentId: string | null;
}

export interface Raised extends Place {
  chat: string;
  asks: boolean;
  actions: NotificationAction[];
  unseen: boolean;
}

interface Host {
  uncover: () => Promise<void>;
  activate: (tabId: string) => void;
  reveal: (session: SessionInfo, environmentId: string | null) => void;
  holds: (tabId: string) => boolean;
  tabOf: (chat: string) => string | null;
}

interface Booked {
  timer: ReturnType<typeof setTimeout>;
  source: string;
  untilBack: boolean;
}

const actionId = ({ requestId, optionId }: NotificationAction) => `${requestId}:${optionId}`;

const bookingKey = (source: string, key: string) => `${source}\n${key}`;

const keptRaised = (): Map<string, Raised> => new Map(JSON.parse(sessionStorage.getItem(RAISED_KEY) ?? "[]"));

const sessionOf = ({ sessionId, projectKey, workingPath }: ChatState): SessionInfo | null =>
  sessionId && projectKey ? sessionInfo({ sessionId, projectKey, path: workingPath }) : null;

class Notifier {
  granted = $state(false);

  #foreground = true;
  #host: Host | null = null;
  #looked: LookedChat[] = [];
  #raised = new Map<string, Raised>();
  #left = new Map<string, Raised>();
  #booked = new Map<string, Booked>();
  #unkeyed = 0;

  start(host: Host) {
    this.#host = host;
    this.#raised = keptRaised();
    if (isDesktop) this.#left = new Map(store.get<[string, Raised][]>(LEFT_KEY, []));
    this.#count();
    const update = () => {
      this.#foreground = inFront();
      if (!this.#foreground) return;
      this.#dropUntilBack();
      this.#see();
    };
    update();
    document.addEventListener("visibilitychange", update);
    window.addEventListener("focus", () => {
      update();
      void this.refresh();
    });
    window.addEventListener("blur", update);
    void this.requestPermission();
    void onSystemNotice(
      (key, action, raised) => this.#acted(key, action, raised),
      (noticed) => this.#openNoticed(noticed),
    ).catch(() => undefined);
  }

  look(chats: LookedChat[]) {
    this.#looked = chats;
    if (this.#foreground) this.#see();
  }

  answered(chat: string) {
    nativeAnswered(chat);
    for (const [key, raised] of [...this.#raised]) if (raised.asks && raised.chat === chat) this.#drop(key);
  }

  #withdraw(chat: string) {
    nativeWithdraw(chat);
    for (const [key, raised] of [...this.#raised]) if (raised.chat === chat) this.#drop(key);
  }

  #drop(key: string) {
    this.#raised.delete(key);
    this.#count();
    void closeSystemNotice(key).catch(() => undefined);
  }

  #count() {
    sessionStorage.setItem(RAISED_KEY, JSON.stringify([...this.#raised]));
    if (isDesktop) store.set(LEFT_KEY, [...this.#raised]);
    showBadge([...this.#raised.values()].filter((raised) => raised.unseen).length);
  }

  #inView(chat: string): boolean {
    return this.#foreground && this.#looked.some(({ tabId, sessionId }) => chat === sessionId || chat === tabId);
  }

  #see() {
    this.#withdraw(APP);
    for (const { tabId, sessionId } of this.#looked) {
      this.#withdraw(tabId);
      if (sessionId) this.#withdraw(sessionId);
    }
  }

  async notify(
    title: string,
    body: string | null,
    source: ChatState | null = null,
    answers: NotificationAction[] | null = null,
  ) {
    if (this.#foreground || companion.focused) return;
    if (source && !openableIn(source.environment, source.projectKey)) return;
    const place = { tabId: source?.tabId ?? null, session: source && sessionOf(source), environmentId: source?.environmentId ?? null };
    const chat = source?.sessionId ?? place.tabId ?? APP;
    const actions = answers?.slice(0, MAX_ACTIONS) ?? [];
    await this.#raise(chat, title, body, { ...place, chat, asks: answers !== null, actions });
  }

  async deliver(title: string, body: string, session: SessionInfo, environmentId: string | null) {
    if (!inCharge()) return;
    const chat = session.sessionId;
    const place = { tabId: this.#host?.tabOf(chat) ?? null, session, environmentId };
    if (!(await this.#raise(`${chat}#${Date.now()}`, title, body, { ...place, chat, asks: false, actions: [] }))) {
      floatNotice.tell(joined(title, body), { label: t("OPEN"), run: () => this.#open(place) });
    }
  }

  async #raise(key: string, title: string, body: string | null, raised: Omit<Raised, "unseen">): Promise<boolean> {
    const taken = companion.takes({ title, body, tabId: raised.tabId });
    if (!taken && !this.granted) return false;
    const noted = { ...raised, unseen: !this.#inView(raised.chat) };
    this.#raised.set(key, noted);
    this.#count();
    if (taken) {
      void closeSystemNotice(key).catch(() => undefined);
      return true;
    }
    const actions = raised.actions.map((item) => ({ id: actionId(item), label: item.label }));
    await showSystemNotice({ key, title, body: body ?? "", actions, raised: noted }).catch(() => undefined);
    return true;
  }

  #acted(key: string, action: string | null, carried?: Raised) {
    const raised = this.#raised.get(key) ?? this.#left.get(key) ?? carried;
    if (!raised) return;
    const chosen = raised.actions.find((item) => actionId(item) === action);
    if (action !== null && !chosen) return;
    this.#drop(key);
    if (!chosen) {
      void this.#open(raised);
      return;
    }
    const profile = backend.find(raised.environmentId);
    void createHttp(() => profile).post("/chat/interaction", { id: chosen.requestId, option_id: chosen.optionId });
  }

  book(notice: ModNotice, source: ChatState, inApp: (title: string, text: string) => void) {
    const id = bookingKey(notice.source, notice.key ?? `#${++this.#unkeyed}`);
    this.#unbook(id);
    const title = joined(t("NOTIF_MOD", notice.plugin ?? notice.source), notice.title !== notice.plugin && notice.title);
    const raise = () => {
      this.#booked.delete(id);
      if (!settings.notifyMods) return;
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
      this.#unbook(bookingKey(source, key));
      return;
    }
    for (const [id, booked] of this.#booked) if (booked.source === source) this.#unbook(id);
  }

  #unbook(id: string) {
    const booked = this.#booked.get(id);
    if (!booked) return;
    clearTimeout(booked.timer);
    this.#booked.delete(id);
  }

  #dropUntilBack() {
    for (const [id, booked] of this.#booked) if (booked.untilBack) this.#unbook(id);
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

  async #open({ tabId, session, environmentId }: Place) {
    if (tabId && companion.open(tabId)) return;
    void this.#focusWindow();
    await this.#host?.uncover();
    if (tabId && this.#host?.holds(tabId)) this.#host.activate(tabId);
    else if (session) this.#host?.reveal(session, environmentId);
  }

  #openNoticed({ chat, url, session }: NoticedChat) {
    const profile = backend.profileOf(url);
    const known = session && servedBy(url, profile) ? parseSession(session) : null;
    void this.#open({ tabId: this.#host?.tabOf(chat) ?? null, session: known, environmentId: profile?.id ?? null });
  }

  activate(chat: ChatState) {
    if (chat.tabId) this.#host?.activate(chat.tabId);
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
