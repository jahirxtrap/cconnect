import { untrack } from "svelte";
import { restoredTabs } from "$lib/data/restoredTabs";
import { settings } from "$lib/data/settings.svelte";
import { TabOpeners, type Opening } from "$lib/data/tabOpeners";
import { can } from "$lib/platform/appWindow";
import { holdChat, releaseChat, releaseMissing, type HeldChat } from "$lib/screens/chat/heldChats.svelte";
import { SharedTabs } from "$lib/screens/chat/sharedTabs.svelte";
import type { ChatState } from "$lib/screens/chat/state.svelte";
import { tabs, type PaneRole } from "$lib/screens/chat/tabs.svelte";
import { agents } from "$lib/services/agents.svelte";
import { listedAgentSession } from "$lib/services/agentSessionsWatch.svelte";
import { backend } from "$lib/services/backend.svelte";

export interface AgentTab {
  id: string;
  pane: PaneRole;
  environmentId: string | null;
  agent: string;
  sessionId: string | null;
  cwd: string;
  title: string | null;
  panelProject: string | null;
  pinned: boolean;
}

export type AgentTabSession = Pick<AgentTab, "title"> & { sessionId: string };

interface StoredTab {
  id?: string;
  env?: string;
  agent: string;
  sid?: string;
  cwd?: string;
  title?: string;
  side?: boolean;
  pproj?: string;
  pin?: boolean;
}

const HOME_PANE: PaneRole = "right";

const PANES: PaneRole[] = ["center", "right"];

const storedOf = (tab: AgentTab): StoredTab => ({
  id: tab.id,
  ...(tab.environmentId ? { env: tab.environmentId } : {}),
  agent: tab.agent,
  ...(tab.sessionId ? { sid: tab.sessionId } : {}),
  ...(tab.cwd ? { cwd: tab.cwd } : {}),
  ...(tab.title ? { title: tab.title } : {}),
  ...(tab.pane === "right" ? { side: true } : {}),
  ...(tab.panelProject === null ? {} : { pproj: tab.panelProject }),
  ...(tab.pinned ? { pin: true } : {}),
});

const openedOf = (stored: StoredTab, id: string): AgentTab => ({
  id,
  pane: stored.side ? "right" : "center",
  environmentId: stored.env ?? null,
  agent: stored.agent,
  sessionId: stored.sid ?? null,
  cwd: stored.cwd ?? "",
  title: stored.title ?? null,
  panelProject: stored.pproj ?? null,
  pinned: stored.pin === true,
});

const profileOf = (environmentId: string | null) => backend.find(environmentId) ?? backend.active;

const folderIn = (environmentId: string | null) => settings.agentFolders[environmentId ?? ""] ?? "";

const keepFolderIn = (environmentId: string | null, folder: string) => {
  if (folderIn(environmentId) !== folder) settings.agentFolders = { ...settings.agentFolders, [environmentId ?? ""]: folder };
};

class AgentTabs {
  #held = new Map<string, HeldChat>();
  readonly #openers = new TabOpeners();
  #places: Record<PaneRole, number> = { center: 0, right: 0 };

  readonly #shared = new SharedTabs<AgentTab, StoredTab>({
    read: () => settings.agentPane,
    write: (raw) => (settings.agentPane = raw),
    prefix: "agent",
    open: openedOf,
    keep: storedOf,
  });
  readonly #center = $derived(this.#chosenIn("center"));
  readonly #right = $derived(this.#chosenIn("right"));

  constructor() {
    for (const tab of this.list) restoredTabs.set(tab.id, tab.sessionId);
  }

  get list(): AgentTab[] {
    return this.#shared.list;
  }

  set list(tabs: AgentTab[]) {
    this.#shared.list = tabs;
  }

  in(pane: PaneRole): AgentTab[] {
    return can.split ? this.list.filter((tab) => tab.pane === pane) : [...this.list];
  }

  activeIn(pane: PaneRole): AgentTab | null {
    return pane === "center" ? this.#center : this.#right;
  }

  roleOf(tab: AgentTab): PaneRole {
    return can.split ? tab.pane : "center";
  }

  #chosenIn(pane: PaneRole): AgentTab | null {
    const group = this.in(pane);
    const index = group.findIndex((tab) => tab.id === settings.agentActive[pane]);
    if (index >= 0) this.#places[pane] = index;
    return group[index < 0 ? Math.min(this.#places[pane], group.length - 1) : index] ?? null;
  }

  #choose(pane: PaneRole, id: string) {
    if (settings.agentActive[pane] !== id) settings.agentActive = { ...settings.agentActive, [pane]: id };
  }

  iconOf(id: string): string | null {
    const tab = this.list.find((item) => item.id === id);
    return tab ? agents.iconOf(profileOf(tab.environmentId), tab.agent) : null;
  }

  activityOf(id: string): string | null {
    const tab = this.list.find((item) => item.id === id);
    if (!tab) return null;
    const listed = tab.sessionId ? listedAgentSession(profileOf(tab.environmentId), tab.agent, tab.sessionId) : null;
    if (listed) return listed.activity;
    const active = this.activeIn(this.roleOf(tab))?.id === id;
    return (active ? this.usableState(tab) : this.#held.get(id)?.chat)?.shownActivity ?? null;
  }

  tabOf(chat: ChatState): AgentTab | null {
    return this.list.find((tab) => tab.id === chat.tabId) ?? null;
  }

  #settle() {
    for (const pane of PANES) {
      const tab = this.activeIn(pane);
      if (tab) this.#choose(pane, tab.id);
    }
  }

  start() {
    this.#settle();
    this.#shared.follow((before) => this.#followStore(before));
    if (!can.services) return;
    $effect(() => {
      const anchor = tabs.active?.environmentId ?? null;
      if (!anchor) return;
      untrack(() => {
        for (const tab of this.list) {
          if (tab.environmentId !== anchor && this.#follows(tab)) this.#moveTo(tab, anchor, false);
        }
      });
    });
  }

  #followStore(before: AgentTab[]) {
    this.#settle();
    releaseMissing(this.#held, this.list);
    const known = new Map(before.map((tab) => [tab.id, tab]));
    for (const tab of this.list) {
      const last = known.get(tab.id);
      const chat = this.#held.get(tab.id)?.chat;
      if (!last || !chat) continue;
      if (tab.sessionId !== last.sessionId) {
        if (tab.sessionId) chat.openAgentSession(tab.sessionId, tab.cwd);
        else chat.startAgentSession(tab.cwd);
      } else if (tab.cwd !== last.cwd && chat.untouched) {
        chat.startAgentSession(tab.cwd);
      }
    }
  }

  ensure(pane: PaneRole) {
    if (this.in(pane).length) return;
    const environmentId = tabs.active?.environmentId ?? backend.activeId;
    const usable = agents.usable(profileOf(environmentId));
    const agent = usable.find((item) => item.id === settings.agentLast) ?? usable[0];
    if (agent) this.open(pane, environmentId, agent.id);
  }

  open(
    pane: PaneRole,
    environmentId: string | null,
    agent: string,
    sessionId: string | null = null,
    cwd = folderIn(environmentId),
    pinned = false,
    title: string | null = null,
    opening: Opening = "blank",
  ): AgentTab {
    const current = this.activeIn(pane);
    const tab: AgentTab = {
      id: crypto.randomUUID(),
      pane: can.split ? pane : (current?.pane ?? HOME_PANE),
      environmentId,
      agent,
      sessionId,
      cwd,
      title,
      panelProject: current?.panelProject ?? null,
      pinned,
    };
    this.list = this.#openers.add(this.list, tab, current, opening);
    if (opening !== "background") this.#choose(pane, tab.id);
    settings.agentLast = agent;
    this.#shared.save();
    return tab;
  }

  newChat(pane: PaneRole) {
    const current = this.activeIn(pane);
    if (!current) {
      this.ensure(pane);
      return;
    }
    this.#openLike(pane, current);
  }

  #openLike(pane: PaneRole, tab: AgentTab) {
    const chat = this.#held.get(tab.id)?.chat;
    this.open(pane, tab.environmentId, tab.agent, null, chat ? this.folderOf(chat) : tab.cwd, tab.pinned);
  }

  load(tab: AgentTab, sessionId: string, cwd: string) {
    this.select(this.roleOf(tab), tab.id);
    this.stateFor(tab).openAgentSession(sessionId, cwd);
  }

  openSession(pane: PaneRole, from: AgentTab, session: AgentTabSession, cwd: string, background = false) {
    const { sessionId, title } = session;
    this.open(pane, from.environmentId, from.agent, sessionId, cwd, false, title, background ? "background" : "beside");
  }

  select(pane: PaneRole, id: string) {
    this.#openers.picked(id, this.activeIn(pane)?.id);
    this.#choose(pane, id);
    settings.agentLast = this.list.find((tab) => tab.id === id)?.agent ?? settings.agentLast;
  }

  close(id: string) {
    const tab = this.list.find((item) => item.id === id);
    if (!tab || (this.#alone(tab) && this.#blank(tab))) return;
    this.#leave(tab);
    releaseChat(this.#held, id);
    this.#shared.save();
  }

  #alone(tab: AgentTab): boolean {
    return this.in(this.roleOf(tab)).length === 1;
  }

  #blank(tab: AgentTab): boolean {
    return !tab.sessionId && (this.#held.get(tab.id)?.chat.untouched ?? true);
  }

  #leave(tab: AgentTab, moved: AgentTab[] = []) {
    const role = this.roleOf(tab);
    if (this.#alone(tab)) this.#openLike(role, tab);
    const shown = this.activeIn(role)?.id === tab.id;
    const next = this.#openers.after(tab.id, this.in(role));
    this.list = [...this.list.filter((item) => item.id !== tab.id), ...moved];
    if (shown && next) this.#choose(role, next);
  }

  move(id: string, toIndex: number) {
    const tab = this.list.find((item) => item.id === id);
    if (!tab) return;
    const group = this.in(this.roleOf(tab));
    const from = group.findIndex((item) => item.id === id);
    const to = Math.min(Math.max(toIndex, 0), group.length - 1);
    if (from < 0 || from === to) return;
    const [moved] = group.splice(from, 1);
    group.splice(to, 0, moved);
    this.list = [...this.list.filter((item) => !group.includes(item)), ...group];
    this.#shared.save();
  }

  moveToPane(id: string, pane: PaneRole) {
    const tab = this.list.find((item) => item.id === id);
    if (!tab || tab.pane === pane) return;
    this.#leave(tab, [{ ...tab, pane }]);
    this.#openers.picked(id, this.activeIn(pane)?.id);
    this.#choose(pane, id);
    this.#shared.save();
  }

  swapPanes() {
    const { center, right } = settings.agentActive;
    this.list = this.list.map((tab) => ({ ...tab, pane: tab.pane === "center" ? "right" : "center" }));
    this.#places = { center: this.#places.right, right: this.#places.center };
    settings.agentActive = { center: right, right: center };
    this.#shared.save();
  }

  setEnvironment(tab: AgentTab, environmentId: string) {
    if (tab.environmentId === environmentId) this.#update(tab.id, { pinned: true });
    else this.#moveTo(tab, environmentId, true);
  }

  #follows(tab: AgentTab): boolean {
    return !tab.pinned && this.#blank(tab);
  }

  #moveTo(tab: AgentTab, environmentId: string, pinned: boolean) {
    const usable = agents.usable(profileOf(environmentId));
    const agent = usable.find((item) => item.id === tab.agent) ?? usable.find((item) => item.id === settings.agentLast) ?? usable[0];
    this.#replace(tab, { environmentId, agent: agent?.id ?? tab.agent, cwd: folderIn(environmentId), pinned });
  }

  setAgent(tab: AgentTab, agent: string) {
    settings.agentLast = agent;
    if (tab.agent === agent) return;
    const chat = this.#held.get(tab.id)?.chat;
    if (chat && !chat.untouched) {
      this.open(this.roleOf(tab), tab.environmentId, agent, null, this.folderOf(chat), tab.pinned);
      return;
    }
    this.#replace(tab, { agent });
  }

  setPanelProject(id: string, projectKey: string | null) {
    this.#update(id, { panelProject: projectKey });
  }

  folderOf(chat: ChatState): string {
    return chat.historyFolder;
  }

  selectProject(chat: ChatState, projectKey: string | null) {
    chat.chooseHistoryProject(projectKey);
    const folder = chat.historyPath ?? chat.defaultCwd;
    if (!folder) return;
    keepFolderIn(chat.environmentId, folder);
    if (chat.untouched) this.restart(chat, folder);
  }

  restart(chat: ChatState, folder = this.folderOf(chat)) {
    if (chat.untouched && chat.cwd === folder) return;
    const tab = this.tabOf(chat);
    if (tab) this.#update(tab.id, { sessionId: null, title: null });
    chat.startAgentSession(folder);
  }

  opened(): ChatState[] {
    return [...this.#held.values()].map((entry) => entry.chat);
  }

  syncVisibility() {
    for (const chat of this.opened()) chat.syncVisibility();
  }

  usableState(tab: AgentTab | null): ChatState | null {
    if (!tab) return null;
    return agents.usable(profileOf(tab.environmentId)).some((item) => item.id === tab.agent) ? this.stateFor(tab) : null;
  }

  stateFor(tab: AgentTab): ChatState {
    return holdChat(
      this.#held,
      tab.id,
      { environmentId: tab.environmentId, sessionId: tab.sessionId, projectKey: null, cwd: tab.cwd, agent: tab.agent },
      (chat) => {
        $effect(() => {
          const cwd = chat.cwd;
          untrack(() => this.#keepFolder(tab.id, chat.environmentId, cwd));
        });
        $effect(() => {
          const session = chat.sessionId;
          if (!session) return;
          const listed = chat.listedEntry;
          const title = listed ? listed.label : chat.agentState?.title || null;
          const talked = chat.messages.length > 0;
          if (listed || talked) untrack(() => this.#update(tab.id, title ? { sessionId: session, title } : { sessionId: session }));
        });
      },
    );
  }

  /** Puts a blank tab with an id of its own in the place of another. */
  #replace(tab: AgentTab, patch: Partial<AgentTab>) {
    const role = this.roleOf(tab);
    const shown = this.activeIn(role)?.id === tab.id;
    const next = { ...tab, ...patch, id: crypto.randomUUID(), sessionId: null, title: null };
    releaseChat(this.#held, tab.id);
    this.list = this.list.map((item) => (item.id === tab.id ? next : item));
    if (shown) this.#choose(role, next.id);
    this.#shared.save();
  }

  #keepFolder(id: string, environmentId: string | null, cwd: string) {
    if (!cwd) return;
    keepFolderIn(environmentId, cwd);
    this.#update(id, { cwd });
  }

  #update(id: string, patch: Partial<AgentTab>) {
    const current = this.list.find((tab) => tab.id === id);
    if (!current) return;
    const next = { ...current, ...patch };
    if ((Object.keys(patch) as (keyof AgentTab)[]).every((key) => current[key] === next[key])) return;
    this.list = this.list.map((tab) => (tab.id === id ? next : tab));
    this.#shared.save();
  }
}

export const agentTabs = new AgentTabs();
