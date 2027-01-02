import { untrack } from "svelte";
import { pendingRewind } from "$lib/app/historyLedger";
import { navigation, ROUTES } from "$lib/app/navigation.svelte";
import { heldChatList, holdChatList, onSessionForgotten } from "$lib/data/chatList.svelte";
import { settings, type VisibilityPrefs } from "$lib/data/settings.svelte";
import { isBusyActivity, sessionIdPreview, sessionLabel, type SessionInfo } from "$lib/data/models";
import { restoredTabs } from "$lib/data/restoredTabs";
import { TabOpeners, type Opening } from "$lib/data/tabOpeners";
import { isTauri } from "$lib/platform";
import { backend, type EnvironmentProfile } from "$lib/services/backend.svelte";
import { holdChat, releaseChat, releaseMissing, type HeldChat } from "./heldChats.svelte";
import { SharedTabs } from "./sharedTabs.svelte";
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

const PLACE_KEYS = ["c", "p", "v", "e"];

const samePlace = (url: string, other: string) => {
  const [one, two] = [url, other].map((item) => new URL(item, window.location.origin).searchParams);
  return PLACE_KEYS.every((key) => one.get(key) === two.get(key));
};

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

const readChatLocation = (): ChatLocation | null => {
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
  #placed = false;
  #movedAway = false;
  #pushOnLanding = false;
  #adopting = false;
  #place = 0;
  #states = new Map<string, HeldChat>();
  readonly #openers = new TabOpeners();

  readonly #shared = new SharedTabs<Tab, StoredTab>({
    read: () => settings.tabsState,
    write: (raw) => (settings.tabsState = raw),
    prefix: "tab",
    open: (stored, id) => this.#opened(stored, id),
    keep: storedOf,
    blank: () => [{ ...this.#default(null), id: "tab0" }],
  });
  readonly #environments = $derived(
    [...new Set(this.list.flatMap((tab) => (this.#listedId(tab) && tab.environmentId ? [tab.environmentId] : [])))].join(),
  );
  readonly #lists = $derived(new Map(this.#environments.split(",").map((id) => [id, heldChatList(backend.find(id))])));
  readonly center = $derived(this.list.filter((tab) => tab.pane === "center"));
  readonly right = $derived(this.list.filter((tab) => tab.pane === "right"));
  readonly active = $derived.by(() => {
    const index = this.center.findIndex((tab) => tab.id === settings.tabsActive);
    if (index >= 0) this.#place = index;
    return this.center[index < 0 ? Math.min(this.#place, this.center.length - 1) : index];
  });
  readonly state = $derived(this.stateFor(this.active));

  get list(): Tab[] {
    return this.#shared.list;
  }

  set list(tabs: Tab[]) {
    this.#shared.list = tabs;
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
    this.#shared.save();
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

    $effect(() =>
      navigation.onLanding((arrived) => {
        if (!onChatRoute() || (this.#pushOnLanding && pendingRewind())) return;
        if (!arrived || this.#movedAway) {
          const pushes = this.#pushOnLanding;
          this.#movedAway = false;
          this.#pushOnLanding = false;
          this.#shownUrl = this.#url();
          if (this.#shownUrl === currentUrl()) return;
          if (pushes) navigation.push(null, this.#shownUrl);
          else navigation.replace(window.history.state, this.#shownUrl);
          return;
        }
        this.#following = true;
        try {
          this.#followHistory();
        } finally {
          this.#following = false;
          this.#shownUrl = currentUrl();
        }
      }),
    );

    $effect(() => onSessionForgotten((sessionId) => this.#forget(sessionId)));

    $effect(() => {
      const held = this.#environments.split(",").filter(Boolean).map((id) => holdChatList(backend.find(id)));
      return () => held.forEach((release) => release());
    });

    this.#shared.follow(() => this.#followStore());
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

  #listedId(tab: Tab): string | null {
    return this.liveState(tab.id)?.listedId ?? tab.sessionId;
  }

  /** The chat of a tab as its server lists it. */
  listed(tab: Tab): SessionInfo | null {
    const id = this.#listedId(tab);
    const sessions = id && tab.environmentId ? this.#lists.get(tab.environmentId)?.sessions : undefined;
    return sessions?.find((session) => session.sessionId === id) ?? null;
  }

  running(tab: Tab): boolean {
    const chat = this.liveState(tab.id);
    return chat ? chat.busy : isBusyActivity(this.listed(tab)?.activity ?? null);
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

  #opened(stored: StoredTab, id: string): Tab {
    return {
      id,
      pane: stored.side ? "right" : "center",
      environmentId: stored.env ?? null,
      cwd: stored.cwd ?? "",
      sessionId: stored.sid ?? null,
      projectKey: stored.proj ?? null,
      title: stored.title ?? null,
      color: stored.color ?? null,
      overrides: { ...this.#environmentOverrides(stored.env ?? null), ...(stored.over ?? {}) },
      panelProject: stored.pproj ?? null,
      listProject: stored.lproj ?? null,
      trashed: stored.trash ?? null,
    };
  }

  #add(tab: Tab, from: Tab | null, opening: Opening): Tab {
    this.list = this.#openers.add(this.list, tab, from, opening);
    if (tab.pane === "center" && opening !== "background") {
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
    const tab = this.#add(this.#blank(environmentId, directory, pane, source), source, "blank");
    if (chosen?.historyProject) this.stateFor(tab).selectHistoryProject(chosen.historyProject);
    if (categoryId) this.stateFor(tab).pendingCategoryId = categoryId;
    return tab;
  }

  openSessionTab(
    session: SessionInfo,
    environmentId: string | null,
    pane: PaneRole,
    from: Tab | null,
    background = false,
  ): Tab {
    const tab = {
      ...this.#blank(environmentId, session.path ?? "", pane),
      sessionId: session.sessionId,
      projectKey: session.projectKey,
      title: sessionLabel(session),
      color: session.color,
    };
    return this.#add(tab, from, background ? "background" : "beside");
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

  applyLiveSessions(environmentId: string | null, sessions: SessionInfo[]) {
    if (!sessions.length) return;
    const byId = new Map(sessions.map((session) => [session.sessionId, session]));
    let changed = false;
    const next = this.list.map((tab) => {
      const session = tab.sessionId && tab.environmentId === environmentId ? byId.get(tab.sessionId) : undefined;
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
    this.picked(id, this.activeId);
    this.activeId = id;
    this.#syncEnvironment();
    this.#persist();
  }

  picked(id: string, left: string | null | undefined) {
    this.#openers.picked(id, left);
  }

  /** Closes a tab and tells which one of its pane comes next. */
  close(id: string): string | null {
    const target = this.list.find((tab) => tab.id === id);
    if (!target) return null;
    releaseChat(this.#states, id);
    return this.#leave(target, this.list.filter((tab) => tab.id !== id));
  }

  #leave(tab: Tab, rest: Tab[]): string | null {
    const next = this.#openers.after(tab.id, tab.pane === "right" ? this.right : this.center);
    if (tab.id === this.activeId && next) this.activeId = next;
    this.list = rest.some((item) => item.pane === "center") ? rest : [...rest, this.#default()];
    this.activeId = this.active.id;
    this.#syncEnvironment();
    this.#persist();
    return next;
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

  /** Moves a tab to the other pane and tells which one comes next in the pane it leaves. */
  moveToPane(id: string, pane: PaneRole): string | null {
    const target = this.list.find((tab) => tab.id === id);
    if (!target || target.pane === pane) return null;
    const next = this.#leave(target, [...this.list.filter((tab) => tab.id !== id), { ...target, pane }]);
    if (pane === "center") this.select(id);
    return next;
  }

  #syncEnvironment() {
    const environmentId = this.active?.environmentId;
    if (environmentId && backend.activeId !== environmentId) backend.select(environmentId);
  }

  #persist() {
    this.syncUrl();
    this.#shared.save();
  }

  syncUrl() {
    if (this.#following) return;
    const target = this.#url();
    if (!onChatRoute()) {
      this.#movedAway ||= target !== this.#shownUrl;
      return;
    }
    const opening = !this.#placed;
    this.#placed = true;
    this.#movedAway = false;
    this.#shownUrl = target;
    if (target === currentUrl()) return;
    const kept = opening || navigation.viewing !== null || samePlace(target, currentUrl());
    if (!kept && pendingRewind()) {
      this.#pushOnLanding = true;
      return;
    }
    if (kept) navigation.replace(window.history.state, target);
    if (!kept || (opening && !isTauri)) navigation.push(null, target);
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
