import { untrack } from "svelte";
import { navigation, ROUTES } from "$lib/app/navigation.svelte";
import { chatListFor, onSessionForgotten } from "$lib/data/chatList.svelte";
import { settings, type VisibilityPrefs } from "$lib/data/settings.svelte";
import { isBusyActivity, sessionIdPreview, sessionLabel, type SessionInfo } from "$lib/data/models";
import { restoredTabs } from "$lib/data/restoredTabs";
import { backend } from "$lib/services/backend.svelte";
import { holdChat, releaseChat, releaseMissing, type HeldChat } from "./heldChats.svelte";
import type { ChatOverrides, ChatState } from "./state.svelte";

export type PaneRole = "center" | "right";

export interface Tab {
  id: string;
  pane: PaneRole;
  environmentId: string | null;
  cwd: string;
  sessionId: string | null;
  projectKey: string | null;
  title: string | null;
  color: string | null;
  overrides: ChatOverrides;
  panelProject: string | null;
  viewTitle?: string | null;
}

interface StoredTab {
  id?: string;
  env?: string;
  cwd?: string;
  sid?: string;
  proj?: string;
  title?: string;
  color?: string;
  side?: boolean;
  over?: Partial<ChatOverrides>;
  pproj?: string;
}

const storedTabs = (raw: string): StoredTab[] => {
  try {
    return (JSON.parse(raw || "{}") as { tabs?: StoredTab[] }).tabs ?? [];
  } catch {
    return [];
  }
};

const storedOf = (tab: Tab): StoredTab => ({
  id: tab.id,
  ...(tab.environmentId ? { env: tab.environmentId } : {}),
  cwd: tab.cwd,
  ...(tab.sessionId ? { sid: tab.sessionId } : {}),
  ...(tab.projectKey ? { proj: tab.projectKey } : {}),
  ...(tab.title ? { title: tab.title } : {}),
  ...(tab.color ? { color: tab.color } : {}),
  ...(tab.pane === "right" ? { side: true } : {}),
  ...(tab.panelProject === null ? {} : { pproj: tab.panelProject }),
  over: tab.overrides,
});

const onChatRoute = () => {
  const path = window.location.pathname;
  return !ROUTES.some((route) => path === route || path.startsWith(`${route}/`));
};

export interface ChatLink {
  sessionId: string;
  projectKey: string;
}

export interface ChatLocation {
  tab: number;
  sessionId: string;
  projectKey: string;
  environmentId: string | null;
  view: boolean;
  right: ChatLink | null;
}

export const readRightLocation = (): ChatLink | null => {
  if (!onChatRoute()) return null;
  const query = new URLSearchParams(window.location.search);
  const sessionId = query.get("r");
  const projectKey = query.get("rp");
  return sessionId && projectKey ? { sessionId, projectKey } : null;
};

export const readFocusedPane = (): PaneRole =>
  onChatRoute() && new URLSearchParams(window.location.search).get("f") === "r" ? "right" : "center";

const readEnvironment = (): string | null | undefined => {
  const id = new URLSearchParams(window.location.search).get("e");
  if (!id) return undefined;
  return backend.environments.find((item) => item.id === id)?.id ?? null;
};

const showsLocation = (tab: Tab, location: ChatLocation) =>
  tab.sessionId === location.sessionId && (location.environmentId === null || tab.environmentId === location.environmentId);

export const readChatLocation = (): ChatLocation | null => {
  if (!onChatRoute()) return null;
  const query = new URLSearchParams(window.location.search);
  const sessionId = query.get("c");
  const projectKey = query.get("p");
  if (!sessionId || !projectKey) return null;
  return {
    tab: Number.parseInt(query.get("t") ?? "0", 10) || 0,
    sessionId,
    projectKey,
    environmentId: readEnvironment() ?? null,
    view: query.get("v") === "1",
    right: readRightLocation(),
  };
};

class Tabs {
  rightActiveId = $state<string | null>(null);
  rightFocused = $state(false);

  #following = false;
  #written = settings.tabsState;
  #states = new Map<string, HeldChat>();
  #parsed = new Map<string, { text: string; tab: Tab }>();
  #pending = $state.raw<Tab[] | null>(null);

  readonly #stored = $derived.by(() => {
    const raw = settings.tabsState;
    return untrack(() => this.#parse(raw));
  });
  readonly center = $derived(this.list.filter((tab) => tab.pane === "center"));
  readonly right = $derived(this.list.filter((tab) => tab.pane === "right"));
  readonly active = $derived(this.center.find((tab) => tab.id === this.activeId) ?? this.center[0]);
  readonly state = $derived(this.stateFor(this.active));

  get list(): Tab[] {
    return this.#pending ?? this.#stored;
  }

  set list(tabs: Tab[]) {
    this.#pending = tabs;
  }

  get activeId(): string {
    return settings.tabsActive;
  }

  set activeId(id: string) {
    settings.tabsActive = id;
  }

  constructor() {
    for (const tab of this.list) restoredTabs.set(tab.id, tab.sessionId);
    const opened = this.center;
    let activeId = opened.some((tab) => tab.id === this.activeId) ? this.activeId : (opened[0] ?? this.list[0]).id;

    const location = readChatLocation();
    if (location && !location.view) {
      const known = opened.find((tab) => showsLocation(tab, location));
      if (known) {
        activeId = known.id;
      } else {
        const target = opened[Math.min(Math.max(location.tab, 0), opened.length - 1)];
        if (target) {
          this.list = this.list.map((tab) =>
            tab.id === target.id
              ? {
                  ...tab,
                  sessionId: location.sessionId,
                  projectKey: location.projectKey,
                  environmentId: location.environmentId ?? tab.environmentId,
                }
              : tab,
          );
          activeId = target.id;
        }
      }
    }

    this.activeId = activeId;
    this.#save();
  }

  start() {
    const opening = readChatLocation();
    if (opening?.view) {
      const target = this.list[Math.min(Math.max(opening.tab, 0), this.list.length - 1)] ?? this.active;
      this.activeId = target.id;
      void this.stateFor(target).openTrashed(opening.sessionId, opening.projectKey);
    }
    this.#syncEnvironment();

    $effect(() => {
      const anchor = backend.active?.id;
      if (!anchor || !this.list.some((tab) => tab.environmentId === null)) return;
      for (const tab of this.list) {
        if (tab.environmentId !== null) continue;
        const entry = this.#states.get(tab.id);
        if (entry) entry.chat.environmentId = anchor;
      }
      this.list = this.list.map((tab) =>
        tab.environmentId === null ? { ...tab, environmentId: anchor } : tab,
      );
      this.#persist();
    });

    $effect(() => {
      const onPopState = () => {
        if (!onChatRoute()) return;
        this.#following = true;
        try {
          this.#followHistory();
        } finally {
          this.#following = false;
        }
      };
      window.addEventListener("popstate", onPopState);
      return () => window.removeEventListener("popstate", onPopState);
    });

    $effect(() => onSessionForgotten((sessionId) => this.#forget(sessionId)));

    $effect(() => {
      const raw = settings.tabsState;
      if (raw === this.#written) return;
      this.#written = raw;
      untrack(() => this.#followStore());
    });
  }

  #followStore() {
    releaseMissing(this.#states, this.list);
    for (const tab of this.list) {
      const chat = this.liveState(tab.id);
      if (!chat || chat.sessionId === tab.sessionId) continue;
      if (tab.environmentId) chat.selectEnvironment(tab.environmentId);
      if (tab.sessionId && tab.projectKey) chat.restoreSession(tab.sessionId, tab.projectKey);
      else chat.newSession();
    }
    this.#syncEnvironment();
  }

  #followHistory() {
    const location = readChatLocation();
    const wanted = readEnvironment();
    const chat = this.stateFor(this.active);
    if (!location || wanted === null) {
      if (wanted && wanted !== chat.environmentId) chat.selectEnvironment(wanted);
      else if (chat.sessionId !== null || chat.viewOnly) chat.newSession();
      return;
    }
    if (location.view) {
      void chat.openTrashed(location.sessionId, location.projectKey);
      return;
    }
    const open = [this.active, ...this.list].find((tab) => showsLocation(tab, location));
    if (open) {
      this.select(open.id);
      return;
    }
    const { sessionId, projectKey, environmentId } = location;
    if (environmentId && environmentId !== chat.environmentId) {
      this.update(this.active.id, { sessionId, projectKey, environmentId });
      chat.selectEnvironment(environmentId);
    }
    chat.restoreSession(sessionId, projectKey);
  }

  #forget(sessionId: string) {
    for (const tab of this.list) {
      if (tab.sessionId !== sessionId) continue;
      const chat = this.liveState(tab.id);
      if (chat && chat.sessionId !== sessionId) continue;
      chat?.newSession();
      this.update(tab.id, { sessionId: null, projectKey: null });
    }
  }

  stateFor(tab: Tab): ChatState {
    return holdChat(
      this.#states,
      tab.id,
      {
        environmentId: tab.environmentId,
        sessionId: tab.sessionId,
        projectKey: tab.projectKey,
        cwd: tab.cwd,
        color: tab.color,
        overrides: tab.overrides,
      },
      (chat) => {
        chat.tabId = tab.id;
        chat.onContextChange = () => this.#syncContext(tab.id, chat);
        chat.onOverrides = (patch) => this.setOverrides(tab.id, patch);
        $effect(() => {
          const view = chat.viewOnly;
          const patch = {
            sessionId: chat.sessionId,
            projectKey: chat.projectKey,
            viewTitle: view ? (view.title ?? sessionIdPreview(view.sessionId)) : (chat.forkPending?.title ?? null),
          };
          untrack(() => this.update(tab.id, patch));
        });
        $effect(() => {
          const sessionId = chat.sessionId;
          const anchor = chat.listedRewind;
          untrack(() => chat.followRewind(sessionId, anchor));
        });
      },
    );
  }

  liveState(id: string): ChatState | null {
    return this.#states.get(id)?.chat ?? null;
  }

  inTerminal(tab: Tab): boolean {
    return settings.chatOpenMode === "terminal" && !this.stateFor(tab).viewOnly;
  }

  running(tab: Tab): boolean {
    const chat = this.liveState(tab.id);
    if (chat) return chat.busy;
    const sessions = tab.sessionId ? chatListFor(backend.find(tab.environmentId))?.sessions : undefined;
    return isBusyActivity(sessions?.find((session) => session.sessionId === tab.sessionId)?.activity ?? null);
  }

  #syncContext(id: string, state: ChatState) {
    const current = this.list.find((tab) => tab.id === id);
    if (!current || (current.environmentId === state.environmentId && current.cwd === state.cwd)) return;
    const session =
      current.environmentId === state.environmentId
        ? {}
        : { sessionId: state.sessionId, projectKey: state.projectKey };
    this.list = this.list.map((tab) =>
      tab.id === id ? { ...tab, environmentId: state.environmentId, cwd: state.cwd, ...session } : tab,
    );
    this.#persist();
  }

  reconnectAll() {
    for (const entry of this.#states.values()) entry.chat.reconnect();
  }

  opened(): ChatState[] {
    return [...this.#states.values()].map((entry) => entry.chat);
  }

  refreshDefaults() {
    for (const chat of this.opened()) void chat.refreshServerInfo();
  }

  applyVisibility(prefs: VisibilityPrefs) {
    settings.visibility = prefs;
    for (const chat of this.opened()) chat.syncVisibility();
  }

  #blank(environmentId: string | null, cwd: string, pane: PaneRole = "center", source: Tab | null = this.active ?? null): Tab {
    return {
      id: crypto.randomUUID(),
      pane,
      environmentId,
      cwd,
      sessionId: null,
      projectKey: null,
      title: null,
      color: null,
      overrides: { ...(source?.overrides ?? this.#environmentOverrides(environmentId)) },
      panelProject: source?.panelProject ?? null,
    };
  }

  #environmentOverrides(environmentId: string | null): ChatOverrides {
    const profile = backend.find(environmentId);
    return {
      model: profile?.model ?? "",
      effort: profile?.effort ?? "",
      ultracode: profile?.ultracode ?? null,
      account: profile?.account ?? "",
      permissionMode: profile?.permissionMode ?? "",
      streaming: profile?.streaming ?? null,
    };
  }

  setPanelProject(id: string, projectKey: string | null) {
    const current = this.list.find((tab) => tab.id === id);
    if (!current || current.panelProject === projectKey) return;
    this.list = this.list.map((tab) =>
      tab.id === current.id ? { ...tab, panelProject: projectKey } : tab,
    );
    this.#persist();
  }

  setOverrides(id: string, patch: Partial<ChatOverrides>) {
    const current = this.list.find((tab) => tab.id === id);
    if (!current) return;
    this.list = this.list.map((tab) =>
      tab.id === id ? { ...tab, overrides: { ...tab.overrides, ...patch } } : tab,
    );
    this.#persist();
  }

  #default(source: Tab | null = this.active ?? null): Tab {
    return this.#blank(backend.active?.id ?? null, backend.active?.directory ?? "", "center", source);
  }

  #parse(raw: string): Tab[] {
    const parsed = new Map<string, { text: string; tab: Tab }>();
    const tabs = storedTabs(raw).map((item, index): Tab => {
      const id = item.id ?? `tab${index}`;
      const text = JSON.stringify(item);
      const known = this.#parsed.get(id);
      const tab =
        known?.text === text
          ? known.tab
          : {
              id,
              pane: (item.side ? "right" : "center") as PaneRole,
              environmentId: item.env ?? null,
              cwd: item.cwd ?? "",
              sessionId: item.sid ?? null,
              projectKey: item.proj ?? null,
              title: item.title ?? null,
              color: item.color ?? null,
              overrides: { ...this.#environmentOverrides(item.env ?? null), ...(item.over ?? {}) },
              panelProject: item.pproj ?? null,
            };
      parsed.set(id, { text, tab });
      return tab;
    });
    this.#parsed = parsed;
    return tabs.length ? tabs : [{ ...this.#default(null), id: "tab0" }];
  }

  #add(tab: Tab): Tab {
    this.list = [...this.list, tab];
    if (tab.pane === "center") {
      this.activeId = tab.id;
      this.#syncEnvironment();
    }
    this.#persist();
    return tab;
  }

  newTab(
    categoryId: string | null = null,
    pane: PaneRole = "center",
    source: Tab | null = (pane === "right" ? this.right.at(-1) : null) ?? this.active ?? null,
  ): Tab {
    const environmentId = source?.environmentId ?? backend.active?.id ?? null;
    const chosen = source ? this.liveState(source.id) : null;
    const directory =
      chosen?.historyPath ?? backend.environments.find((item) => item.id === environmentId)?.directory ?? "";
    const tab = this.#add(this.#blank(environmentId, directory, pane, source));
    if (chosen?.historyProject) this.stateFor(tab).selectHistoryProject(chosen.historyProject);
    if (categoryId) this.stateFor(tab).pendingCategoryId = categoryId;
    return tab;
  }

  openSessionTab(session: SessionInfo, environmentId: string | null, pane: PaneRole = "center"): Tab {
    return this.#add({
      ...this.#blank(environmentId, session.path ?? "", pane),
      sessionId: session.sessionId,
      projectKey: session.projectKey,
      title: sessionLabel(session),
      color: session.color,
    });
  }

  updateActive(patch: Partial<Omit<Tab, "id">>) {
    if (this.active) this.update(this.active.id, patch);
  }

  update(id: string, patch: Partial<Omit<Tab, "id">>) {
    const current = this.list.find((tab) => tab.id === id);
    if (!current) return;
    const next = { ...current, ...patch };
    if (next.sessionId === null) {
      next.title = null;
      next.color = null;
    }
    if (next.viewTitle) next.title = next.viewTitle;
    const changed = Object.keys(patch).some((key) => current[key as keyof Tab] !== next[key as keyof Tab]);
    if (!changed) return;
    this.list = this.list.map((tab) => (tab.id === current.id ? next : tab));
    this.#persist();
  }

  applyLiveSessions(sessions: SessionInfo[]) {
    if (!sessions.length) return;
    const byId = new Map(sessions.map((session) => [session.sessionId, session]));
    let changed = false;
    const next = this.list.map((tab) => {
      const session = tab.sessionId ? byId.get(tab.sessionId) : undefined;
      if (!session) return tab;
      const title = sessionLabel(session);
      if (tab.title === title && tab.color === session.color) return tab;
      changed = true;
      return { ...tab, title, color: session.color };
    });
    if (!changed) return;
    this.list = next;
    this.#persist();
  }

  select(id: string) {
    if (id === this.activeId || !this.center.some((tab) => tab.id === id)) return;
    this.activeId = id;
    this.#syncEnvironment();
    this.#persist();
  }

  close(id: string) {
    const target = this.list.find((tab) => tab.id === id);
    if (!target) return;
    const group = this.list.filter((tab) => tab.pane === target.pane);
    const index = group.findIndex((tab) => tab.id === id);
    releaseChat(this.#states, id);
    let next = this.list.filter((tab) => tab.id !== id);
    if (!next.some((tab) => tab.pane === "center")) next = [...next, this.#default()];
    this.list = next;
    if (this.activeId === id) {
      const siblings = next.filter((tab) => tab.pane === target.pane);
      this.activeId = siblings[Math.min(index, siblings.length - 1)]?.id ?? this.center[0].id;
    }
    this.#syncEnvironment();
    this.#persist();
  }

  move(id: string, toIndex: number) {
    const target = this.list.find((tab) => tab.id === id);
    if (!target) return;
    const group = this.list.filter((tab) => tab.pane === target.pane);
    const from = group.findIndex((tab) => tab.id === id);
    const to = Math.min(Math.max(toIndex, 0), group.length - 1);
    if (from < 0 || from === to) return;
    const [moved] = group.splice(from, 1);
    group.splice(to, 0, moved);
    const others = this.list.filter((tab) => tab.pane !== target.pane);
    this.list = target.pane === "center" ? [...group, ...others] : [...others, ...group];
  }

  swapPanes() {
    this.list = this.list.map((tab) => ({
      ...tab,
      pane: tab.pane === "center" ? ("right" as PaneRole) : ("center" as PaneRole),
    }));
  }

  commit() {
    this.#persist();
  }

  moveToPane(id: string, pane: PaneRole) {
    const target = this.list.find((tab) => tab.id === id);
    if (!target || target.pane === pane) return;
    const index = this.center.findIndex((tab) => tab.id === id);
    let next = [...this.list.filter((tab) => tab.id !== id), { ...target, pane }];
    if (!next.some((tab) => tab.pane === "center")) next = [...next, this.#default()];
    this.list = next;
    if (pane === "center") this.activeId = id;
    else if (this.activeId === id) {
      this.activeId = this.center[Math.min(index, this.center.length - 1)].id;
    }
    this.#syncEnvironment();
    this.#persist();
  }

  #syncEnvironment() {
    const environmentId = this.active?.environmentId;
    if (environmentId && backend.activeId !== environmentId) backend.select(environmentId);
  }

  #persist() {
    this.syncUrl();
    this.#save();
  }

  #save() {
    if (!this.#pending) return;
    this.#written = JSON.stringify({ tabs: this.#pending.map(storedOf) });
    settings.tabsState = this.#written;
    this.#pending = null;
  }

  syncUrl() {
    if (!onChatRoute() || this.#following) return;
    const current = this.active;
    const index = Math.max(
      this.center.findIndex((tab) => tab.id === this.activeId),
      0,
    );
    const view = current ? this.stateFor(current).viewOnly : null;
    const chat = view ?? (current?.sessionId && current.projectKey ? current : null);
    const query = new URLSearchParams();
    if (chat) {
      query.set("t", String(index));
      query.set("c", chat.sessionId!);
      query.set("p", chat.projectKey!);
      if (view) query.set("v", "1");
    }
    if (current?.environmentId) query.set("e", current.environmentId);
    const beside = this.right.find((tab) => tab.id === this.rightActiveId);
    if (beside?.sessionId && beside.projectKey) {
      query.set("r", beside.sessionId);
      query.set("rp", beside.projectKey);
    }
    if (this.rightFocused) query.set("f", "r");
    const search = query.toString();
    const target = search ? `/?${search}` : "/";
    if (target === window.location.pathname + window.location.search) return;
    if (navigation.previewOverlay) navigation.replace(window.history.state, target);
    else navigation.push(null, target);
  }
}

export const tabs = new Tabs();
