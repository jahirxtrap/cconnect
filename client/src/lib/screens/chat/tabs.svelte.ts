import { untrack } from "svelte";
import { navigation, ROUTES } from "$lib/app/navigation.svelte";
import { chatListFor, onSessionForgotten } from "$lib/data/chatList.svelte";
import { settings, type VisibilityPrefs } from "$lib/data/settings.svelte";
import { isBusyActivity, sessionIdPreview, sessionLabel, type SessionInfo } from "$lib/data/models";
import { restoredTabs } from "$lib/data/restoredTabs";
import { backend, type EnvironmentProfile } from "$lib/services/backend.svelte";
import { holdChat, releaseChat, releaseMissing, type HeldChat } from "./heldChats.svelte";
import type { ChatLink, ChatOverrides, ChatPlace, ChatState } from "./state.svelte";

export type PaneRole = "center" | "right";

export interface Tab extends ChatPlace {
  id: string;
  pane: PaneRole;
  title: string | null;
  color: string | null;
  overrides: ChatOverrides;
  panelProject: string | null;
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
  lproj?: string;
  trash?: ChatLink;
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
  ...(tab.listProject === null ? {} : { lproj: tab.listProject }),
  ...(tab.trashed ? { trash: tab.trashed } : {}),
  over: tab.overrides,
});

const currentUrl = () => window.location.pathname + window.location.search;

const onChatRoute = () => {
  const path = window.location.pathname;
  return !ROUTES.some((route) => path === route || path.startsWith(`${route}/`));
};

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
  #shownUrl = currentUrl();
  #movedAway = false;
  #adopting = false;
  #place = 0;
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
  readonly active = $derived.by(() => {
    const index = this.center.findIndex((tab) => tab.id === settings.tabsActive);
    if (index >= 0) this.#place = index;
    return this.center[index < 0 ? Math.min(this.#place, this.center.length - 1) : index];
  });
  readonly state = $derived(this.stateFor(this.active));

  get list(): Tab[] {
    return this.#pending ?? this.#stored;
  }

  set list(tabs: Tab[]) {
    this.#pending = tabs;
  }

  get activeId(): string {
    return this.active?.id ?? "";
  }

  set activeId(id: string) {
    settings.tabsActive = id;
  }

  constructor() {
    for (const tab of this.list) restoredTabs.set(tab.id, tab.sessionId);
    const opened = this.center;
    let activeId = (this.active ?? this.list[0]).id;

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
      const chat = this.stateFor(target);
      if (chat.place.trashed?.sessionId !== opening.sessionId) {
        void chat.openTrashed(opening.sessionId, opening.projectKey);
      }
    }
    this.#syncEnvironment();

    const revisions = new Map<string, number>();
    $effect(() => {
      for (const profile of backend.environments) {
        const revision = backend.directoryRevisionOf(profile);
        const known = revisions.get(profile.id);
        revisions.set(profile.id, revision);
        if (known !== undefined && known !== revision) untrack(() => this.#useDefaults(profile));
      }
    });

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
        if (this.#movedAway) {
          this.#movedAway = false;
          this.#shownUrl = this.#url();
          navigation.replace(window.history.state, this.#shownUrl);
          return;
        }
        this.#following = true;
        try {
          this.#followHistory();
        } finally {
          this.#following = false;
          this.#shownUrl = currentUrl();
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
    this.activeId = this.active.id;
    releaseMissing(this.#states, this.list);
    this.#adopting = true;
    try {
      for (const tab of this.list) this.liveState(tab.id)?.follow(tab, tab.overrides);
    } finally {
      this.#adopting = false;
    }
    this.#syncEnvironment();
    this.syncUrl();
  }

  #useDefaults({ id, directory }: EnvironmentProfile) {
    for (const tab of this.list) {
      if (tab.environmentId !== id) continue;
      this.update(tab.id, { listProject: null, ...(tab.sessionId ? {} : { cwd: directory }) });
    }
  }

  #followHistory() {
    const location = readChatLocation();
    const wanted = readEnvironment();
    const chat = this.stateFor(this.active);
    if (!location || wanted === null) {
      if (wanted && wanted !== chat.environmentId) chat.selectEnvironment(wanted);
      else if (chat.sessionId !== null || chat.place.trashed) chat.newSession();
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
      tab,
      (chat) => {
        chat.tabId = tab.id;
        chat.onOverrides = (patch) => this.setOverrides(tab.id, patch);
        $effect(() => {
          const { place, viewOnly: view } = chat;
          const title = view ? (view.title ?? sessionIdPreview(view.sessionId)) : chat.forkPending?.title;
          untrack(() => this.update(tab.id, { ...place, ...(title ? { title } : {}) }));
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
    const { viewOnly, media } = this.stateFor(tab);
    return settings.chatOpenMode === "terminal" && !viewOnly && !media;
  }

  running(tab: Tab): boolean {
    const chat = this.liveState(tab.id);
    if (chat) return chat.busy;
    const sessions = tab.sessionId ? chatListFor(backend.find(tab.environmentId))?.sessions : undefined;
    return isBusyActivity(sessions?.find((session) => session.sessionId === tab.sessionId)?.activity ?? null);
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
      listProject: null,
      trashed: null,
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
      media: null,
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
    if (this.#adopting) return;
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
              listProject: item.lproj ?? null,
              trashed: item.trash ?? null,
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

  update(id: string, patch: Partial<Omit<Tab, "id">>) {
    const current = this.list.find((tab) => tab.id === id);
    if (!current) return;
    const next = { ...current, ...patch };
    if (patch.sessionId === null) {
      next.title = patch.title ?? (next.trashed ? current.title : null);
      next.color = null;
    }
    if (JSON.stringify(storedOf(next)) === JSON.stringify(storedOf(current))) return;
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
    if (!this.list.some((tab) => tab.id === id)) return;
    releaseChat(this.#states, id);
    let next = this.list.filter((tab) => tab.id !== id);
    if (!next.some((tab) => tab.pane === "center")) next = [...next, this.#default()];
    this.list = next;
    this.activeId = this.active.id;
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
    let next = [...this.list.filter((tab) => tab.id !== id), { ...target, pane }];
    if (!next.some((tab) => tab.pane === "center")) next = [...next, this.#default()];
    this.list = next;
    this.activeId = pane === "center" ? id : this.active.id;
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
    const raw = JSON.stringify({ tabs: this.#pending.map(storedOf) });
    if (settings.tabsState === this.#written) this.#written = raw;
    settings.tabsState = raw;
    this.#pending = null;
  }

  syncUrl() {
    if (this.#following) return;
    const target = this.#url();
    if (!onChatRoute()) {
      this.#movedAway ||= target !== this.#shownUrl;
      return;
    }
    this.#movedAway = false;
    this.#shownUrl = target;
    if (target === currentUrl()) return;
    if (navigation.previewOverlay) navigation.replace(window.history.state, target);
    else navigation.push(null, target);
  }

  #url(): string {
    const current = this.active;
    const index = Math.max(
      this.center.findIndex((tab) => tab.id === this.activeId),
      0,
    );
    const view = current ? this.stateFor(current).place.trashed : null;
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
    return search ? `/?${search}` : "/";
  }
}

export const tabs = new Tabs();
