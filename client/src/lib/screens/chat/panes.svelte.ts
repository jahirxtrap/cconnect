import { untrack } from "svelte";
import type { SessionInfo } from "$lib/data/models";
import { paneFocus, type Pane } from "$lib/data/paneFocus.svelte";
import { settings } from "$lib/data/settings.svelte";
import { tabByDigit } from "$lib/data/tabOpeners";
import { isMobile } from "$lib/platform";
import { can } from "$lib/platform/appWindow";
import { companion } from "$lib/platform/companion.svelte";
import { layout } from "$lib/platform/layout.svelte";
import type { ClaudeKind } from "$lib/screens/claude/ClaudeDetail.svelte";
import { agentTabs, type AgentTab, type AgentTabSession } from "$lib/screens/agents/agentTabs.svelte";
import { navigation } from "$lib/app/navigation.svelte";
import { closeDatabaseObject, closeProjectFile, opened, openedObject } from "$lib/app/viewer.svelte";
import { agents } from "$lib/services/agents.svelte";
import { backend } from "$lib/services/backend.svelte";
import { leavingTab } from "./leavingTab.svelte";
import { readFocusedPane, readRightLocation, tabs, type PaneRole } from "./tabs.svelte";

export type RightKind =
  | "terminal"
  | "chat"
  | "notes"
  | "monitor"
  | "claude"
  | "shared"
  | "project"
  | "browser"
  | "mods"
  | "agents"
  | "databases"
  | "devices"
  | "connections";

const KINDS: RightKind[] = [
  "terminal",
  "chat",
  "notes",
  "monitor",
  "claude",
  "shared",
  "project",
  "browser",
  "mods",
  "agents",
  "databases",
  "devices",
  "connections",
];

const DEFAULT_TOOL: RightKind = "terminal";

const CHAT: RightKind = "chat";

const AGENTS: RightKind = "agents";

const BOTH_PANES: RightKind[] = [CHAT, AGENTS];

const PROJECT: RightKind = "project";

const DATABASES: RightKind = "databases";

const FILE_VIEWS: RightKind[] = [PROJECT, "shared"];

const SOLE_PANE: PaneRole = "center";

const SCOPE: Record<RightKind, Pane> = {
  terminal: "terminal",
  chat: "chat",
  notes: "chat",
  monitor: "chat",
  claude: "chat",
  shared: "shared",
  project: "chat",
  browser: "browser",
  mods: "mods",
  agents: "chat",
  databases: "chat",
  devices: "chat",
  connections: "chat",
};

interface StoredRight {
  open?: boolean;
  kind?: string;
  tab?: number;
  center?: string;
}

export interface SideList {
  kind: RightKind;
  role: PaneRole;
}

interface PaneLayout {
  mobile: boolean;
  open: boolean;
  center: RightKind;
  right: RightKind;
}

const otherPane = (role: PaneRole): PaneRole => (role === "center" ? "right" : "center");

const listAt = (shown: PaneLayout, role: PaneRole): SideList | null => {
  if (shown.mobile) return { kind: shown.center === AGENTS ? AGENTS : CHAT, role: "center" };
  if (role === "right" && !shown.open) return null;
  const kind = role === "center" ? shown.center : shown.right;
  return BOTH_PANES.includes(kind) ? { kind, role } : null;
};

const isChatView = (kind: RightKind) => kind === CHAT;

const storedIn = (raw: string): StoredRight => {
  try {
    return JSON.parse(raw || "{}") as StoredRight;
  } catch {
    return {};
  }
};

const restoredKind = (stored: string | undefined, fallback: RightKind): RightKind =>
  KINDS.includes(stored as RightKind) ? (stored as RightKind) : fallback;

class Panes {
  open = $state(false);
  kind = $state<RightKind>(DEFAULT_TOOL);
  centerKind = $state<RightKind>(CHAT);
  rightTabId = $state<string | null>(null);
  focused = $state<PaneRole>("center");
  dropTarget = $state<PaneRole | null>(null);
  previewing = $state(false);
  centerView = $state(settings.viewInCenter);
  claudeDetail = $state<ClaudeKind | null>(null);
  monitorLogs = $state(false);
  noteId = $state<string | null>(null);
  history = $state<Record<PaneRole, boolean>>({ center: false, right: false });

  #wideOpen = false;
  #claims = new Map<PaneRole, Pane>();
  #mobile = layout.mobile;
  #tool = $state<RightKind>(DEFAULT_TOOL);
  #listed: SideList = { kind: CHAT, role: "center" };

  readonly chatCentered = $derived(this.centerKind === CHAT);

  readonly listCentered = $derived(BOTH_PANES.includes(this.centerKind));

  readonly tool = $derived(this.#tool === this.centerKind ? DEFAULT_TOOL : this.#tool);

  readonly overlaid = $derived(this.open && this.kind !== this.centerKind);

  readonly split = $derived(this.open && !layout.mobile);

  readonly swappable = $derived(
    layout.mobile ? this.open && BOTH_PANES.includes(this.kind) && this.kind !== this.centerKind : this.split,
  );

  readonly rightTab = $derived(
    tabs.right.find((tab) => tab.id === this.rightTabId) ?? tabs.right[0] ?? null,
  );

  readonly viewed = $derived<RightKind | null>(
    opened.path !== null ? PROJECT : openedObject.connection !== null ? DATABASES : null,
  );

  readonly viewing = $derived(this.previewing || this.viewed !== null);

  readonly target = $derived<PaneRole>(
    this.groupAt(this.focused) ?? this.groupAt(otherPane(this.focused)) ?? "center",
  );

  readonly onSecondary = $derived(this.target === "right");

  readonly onTool = $derived(this.shownAt(this.focused) && !isChatView(this.viewAt(this.focused)));

  readonly focusedTab = $derived(this.target === "right" && this.rightTab ? this.rightTab : tabs.active);

  readonly focusedChat = $derived(this.focusedTab ? tabs.stateFor(this.focusedTab) : tabs.state);

  readonly contextRole = $derived<PaneRole | null>(
    [this.focused, otherPane(this.focused)].find(
      (role) => this.shownAt(role) && BOTH_PANES.includes(this.viewAt(role)),
    ) ?? null,
  );

  readonly contextAgentTab = $derived.by(() => {
    if (this.contextRole === null || this.viewAt(this.contextRole) !== AGENTS) return null;
    const tab = agentTabs.activeIn(this.contextRole);
    return agentTabs.usableState(tab) ? tab : null;
  });

  readonly contextTabId = $derived((this.contextAgentTab ?? this.focusedTab)?.id ?? null);

  readonly #mainKind = $derived<RightKind>(storedIn(settings.mainRightPane).center === AGENTS ? AGENTS : CHAT);

  readonly contextChat = $derived(this.contextAgentTab ? agentTabs.stateFor(this.contextAgentTab) : this.focusedChat);

  readonly list = $derived.by((): SideList => {
    const focused = this.focused;
    const shown: PaneLayout = { mobile: layout.mobile, open: this.open, center: this.centerKind, right: this.kind };
    this.#listed = listAt(shown, focused) ?? listAt(shown, otherPane(focused)) ?? this.#listed;
    return this.#listed;
  });

  readonly listChat = $derived.by(() => {
    if (this.list.kind !== CHAT) return this.focusedChat;
    const tab = this.list.role === "right" ? this.rightTab : tabs.active;
    return tab ? tabs.stateFor(tab) : tabs.state;
  });

  readonly listEnvironment = $derived(
    this.list.kind === AGENTS
      ? (agentTabs.activeIn(this.list.role)?.environmentId ?? null)
      : this.listChat.environmentId,
  );

  readonly filesRole = $derived<PaneRole>(
    this.shownAt(this.focused) && FILE_VIEWS.includes(this.viewAt(this.focused))
      ? this.focused
      : (FILE_VIEWS.map((kind) => this.roleOf(kind)).find((role) => role !== null) ?? "right"),
  );

  readonly busyRole = $derived.by((): PaneRole | null => {
    if (layout.mobile || !this.centerView || !this.viewing) return null;
    return otherPane(this.previewing ? this.filesRole : ((this.viewed && this.roleOf(this.viewed)) ?? "right"));
  });

  readonly centerBusy = $derived(this.busyRole === "center");

  readonly previewFits = $derived(this.open || this.filesRole === "center");

  constructor() {
    const stored = storedIn(settings.rightPane);
    this.kind = restoredKind(stored.kind, DEFAULT_TOOL);
    this.centerKind = restoredKind(stored.center, CHAT);
    if (this.centerKind === this.kind && !BOTH_PANES.includes(this.kind)) this.centerKind = CHAT;
    if (this.kind !== this.centerKind) this.#tool = this.kind;
    this.#wideOpen = stored.open === true;
    this.open = this.#wideOpen && !layout.mobile && can.split;
    this.rightTabId = tabs.right[stored.tab ?? 0]?.id ?? tabs.right[0]?.id ?? null;
    if (layout.mobile) this.#mainInCenter();

    this.focused = this.open ? readFocusedPane() : "center";
    const link = readRightLocation();
    if (link) {
      const known = tabs.right.find((tab) => tab.sessionId === link.sessionId);
      this.rightTabId =
        known?.id ??
        tabs.openSessionTab(
          { sessionId: link.sessionId, projectKey: link.projectKey } as SessionInfo,
          tabs.active?.environmentId ?? null,
          "right",
          this.rightTab,
        ).id;
      this.kind = CHAT;
      this.open = true;
    }
    tabs.rightActiveId = this.#shownRight();
    tabs.rightFocused = this.focused === "right";
  }

  start() {
    this.syncEnvironment();
    if (can.services) $effect(() => this.#holdCompanionChat());
    if (!can.follows) return;
    $effect(() => {
      const kind = this.#mainKind;
      untrack(() => this.#showAlone(kind));
      const onVisibility = () => {
        if (document.hidden) this.#showAlone(kind);
      };
      document.addEventListener("visibilitychange", onVisibility);
      return () => document.removeEventListener("visibilitychange", onVisibility);
    });
  }

  /** Opens here too the chat the Companion has in front, which this window tells about. */
  #holdCompanionChat() {
    if (!companion.shown) return;
    const front = settings.companionFront;
    const kind = storedIn(front.rightPane).center ?? CHAT;
    const agent = kind === AGENTS ? agentTabs.list.find((tab) => tab.id === front.agentTab) : undefined;
    const chat = kind === CHAT && !isMobile ? tabs.list.find((tab) => tab.id === front.tab) : undefined;
    const profile = agent ? backend.find(agent.environmentId) : null;
    const listed = agents.listOf(profile);
    untrack(() => {
      if (agent && listed) agentTabs.usableState(agent);
      else if (agent) void agents.refresh(profile);
      if (chat) tabs.stateFor(chat);
    });
  }

  #showAlone(kind: RightKind) {
    if (this.centerKind !== kind) this.setView(SOLE_PANE, kind);
  }

  viewAt(role: PaneRole): RightKind {
    return role === "center" ? this.centerKind : this.kind;
  }

  shownAt(role: PaneRole): boolean {
    return role === "center" || this.open;
  }

  roleOf(kind: RightKind): PaneRole | null {
    if (this.centerKind === kind) return "center";
    return this.open && this.kind === kind ? "right" : null;
  }

  shows(kind: RightKind): boolean {
    return this.roleOf(kind) !== null;
  }

  groupAt(role: PaneRole): PaneRole | null {
    return this.shownAt(role) && isChatView(this.viewAt(role)) ? role : null;
  }

  tabAt(role: PaneRole) {
    if (this.groupAt(role) === null) return null;
    return role === "right" ? this.rightTab : (tabs.active ?? null);
  }

  chatAt(role: PaneRole) {
    const tab = this.tabAt(role);
    if (tab) return tabs.stateFor(tab);
    return this.shownAt(role) && this.viewAt(role) === AGENTS ? agentTabs.usableState(agentTabs.activeIn(role)) : null;
  }

  chatsInView() {
    const roles: PaneRole[] = !this.open ? ["center"] : layout.mobile ? ["right"] : ["center", "right"];
    return roles.flatMap((role) => this.chatAt(role) ?? []);
  }

  environmentAt(role: PaneRole): string | null {
    if (this.groupAt(role) !== null) return this.tabAt(role)?.environmentId ?? null;
    if (this.shownAt(role) && this.viewAt(role) === AGENTS) return agentTabs.activeIn(role)?.environmentId ?? null;
    return backend.activeId;
  }

  historyInList(role: PaneRole): boolean {
    return !layout.mobile || role === "center";
  }

  historyShown(role: PaneRole): boolean {
    return this.history[role] && !this.historyInList(role);
  }

  canOpenRight(role: PaneRole): boolean {
    return !layout.mobile && can.split && role === "center";
  }

  offers(kind: RightKind): boolean {
    return kind === CHAT || !can.views || can.views.includes(kind);
  }

  revealList() {
    const { kind, role } = this.list;
    if (this.shownAt(role) && this.viewAt(role) === kind) return;
    if (kind === CHAT) this.focus(this.#bring(role));
    else this.setView(role, kind);
    this.commit();
  }

  newListChat() {
    const { kind, role } = this.list;
    if (kind === AGENTS) {
      const chat = agentTabs.usableState(agentTabs.activeIn(role));
      if (chat) agentTabs.restart(chat, agentTabs.folderOf(chat));
    } else {
      this.listChat.newSession();
    }
    this.revealList();
  }

  loadAgentSession(role: PaneRole, sessionId: string, cwd: string) {
    const tab = agentTabs.activeIn(role);
    if (!tab) return;
    agentTabs.load(tab, sessionId, cwd);
    this.#showAgents(role);
  }

  openAgentTab(from: PaneRole, to: PaneRole, session: AgentTabSession, cwd: string, background = false) {
    const tab = agentTabs.activeIn(from);
    if (!tab) return;
    agentTabs.openSession(to, tab, session, cwd, background);
    if (!background) this.#showAgents(to);
  }

  #showAgents(role: PaneRole) {
    if (this.shownAt(role) && this.viewAt(role) === AGENTS) this.focus(role);
    else this.setView(role, AGENTS);
    this.commit();
  }

  swap() {
    if (!this.swappable) return;
    const center = this.centerKind;
    this.centerKind = this.kind;
    this.#place("right", center);
    this.#swapTabs();
    if (layout.mobile) this.open = false;
    this.#settleChats();
    this.focus(layout.mobile ? "center" : otherPane(this.focused));
    this.commit();
  }

  #swapTabs() {
    const active = tabs.activeId;
    tabs.swapPanes();
    if (!tabs.center.length) tabs.newTab(null, "center");
    tabs.activeId = this.rightTabId ?? tabs.center[0]?.id ?? active;
    this.rightTabId = active;
    agentTabs.swapPanes();
  }

  setView(role: PaneRole, kind: RightKind) {
    if (!this.offers(kind)) return;
    const at = can.split ? role : SOLE_PANE;
    this.previewing = false;
    const other = otherPane(at);
    if (this.viewAt(other) === kind && !BOTH_PANES.includes(kind)) this.#place(other, this.viewAt(at));
    this.#place(at, kind);
    if (at === "right") this.open = true;
    if (!this.shows(PROJECT)) closeProjectFile();
    if (!this.shows(DATABASES)) closeDatabaseObject();
    this.#settleChats();
    this.focus(at);
    this.commit();
  }

  setKind(kind: RightKind) {
    this.setView("right", kind);
  }

  show(kind: RightKind) {
    const at = this.roleOf(kind);
    if (at) {
      this.focus(at);
      this.commit();
      return;
    }
    this.setView("right", kind);
  }

  adoptLayout(mobile: boolean) {
    if (mobile === this.#mobile) return;
    this.#mobile = mobile;
    if (mobile) this.#mainInCenter();
    this.setOpen(mobile ? false : this.#wideOpen);
  }

  setOpen(open: boolean) {
    if (!can.split) return;
    this.open = open;
    this.#settleChats();
    this.focus(open ? "right" : "center");
    this.commit();
  }

  #place(role: PaneRole, kind: RightKind) {
    if (this.viewAt(role) !== kind) this.history[role] = false;
    if (role === "center") {
      this.centerKind = kind;
      return;
    }
    this.kind = kind;
    if (kind !== this.centerKind) this.#tool = kind;
  }

  #mainInCenter() {
    if (BOTH_PANES.includes(this.centerKind)) return;
    const away = this.centerKind;
    this.centerKind = CHAT;
    this.#place("right", away);
  }

  #bring(role: PaneRole): PaneRole {
    if (this.groupAt(role) !== null) return role;
    if (role === "right") {
      this.#place("right", CHAT);
      this.open = true;
      return "right";
    }
    const away = this.centerKind;
    this.centerKind = CHAT;
    if (this.shows(away) || isChatView(this.kind)) return "center";
    this.#place("right", away);
    if (away === AGENTS) agentTabs.swapPanes();
    return "center";
  }

  #settleChats() {
    if (!can.split) return;
    if (!(this.open && this.kind === CHAT)) {
      this.#dropBlankChats();
      return;
    }
    if (!this.rightTab) this.rightTabId = tabs.newTab(null, "right").id;
  }

  #shownRight(): string | null {
    return this.kind === CHAT ? (this.rightTab?.id ?? null) : null;
  }

  #dropBlankChats() {
    for (const tab of tabs.right) {
      if (tab.sessionId !== null) continue;
      const state = tabs.liveState(tab.id);
      if (state && !state.untouched) continue;
      if (tab.id === this.rightTabId) this.rightTabId = null;
      tabs.close(tab.id);
    }
  }

  showCenterView(value: boolean) {
    this.centerView = value;
    settings.viewInCenter = value;
    if (!this.viewing) return;
    if (!value && this.filesRole === "right") this.open = true;
    this.focus(value ? (this.busyRole ?? this.filesRole) : this.filesRole);
    this.commit();
  }

  showPreview() {
    this.previewing = true;
    if (this.filesRole === "right" || this.busyRole === "right") this.open = true;
    this.focus(this.filesRole);
    this.commit();
  }

  closePreview() {
    if (!this.previewing) return;
    this.previewing = false;
    this.focus(this.filesRole);
    this.commit();
  }

  readonly agentsFocused = $derived<PaneRole | null>(
    this.shownAt(this.focused) && this.viewAt(this.focused) === AGENTS ? this.focused : null,
  );

  #agentStep(delta: number, move: boolean) {
    const role = this.agentsFocused;
    const current = role ? agentTabs.activeIn(role) : null;
    if (!role || !current) return;
    const group = agentTabs.in(role);
    const index = group.findIndex((tab) => tab.id === (leavingTab.next ?? current.id));
    if (move) agentTabs.move(current.id, index + delta);
    else if (group.length > 1) this.pickAgent(role, group[(index + delta + group.length) % group.length].id);
  }

  pickChat(role: PaneRole, id: string) {
    const from = role === "right" ? this.rightTab?.id : tabs.activeId;
    leavingTab.goTo(from ?? null, id, () => (role === "right" ? this.showTab(id) : tabs.select(id)));
  }

  pickAgent(role: PaneRole, id: string) {
    leavingTab.goTo(agentTabs.activeIn(role)?.id ?? null, id, () => agentTabs.select(role, id));
  }

  newFocused() {
    if (this.agentsFocused) agentTabs.newChat(this.agentsFocused);
    else this.newTab();
  }

  selectSibling(delta: number) {
    if (this.agentsFocused) return this.#agentStep(delta, false);
    if (this.onTool) return false;
    const group = this.target === "right" ? tabs.right : tabs.center;
    if (group.length < 2) return;
    const currentId = leavingTab.next ?? (this.target === "right" ? this.rightTab?.id : tabs.activeId);
    const index = group.findIndex((tab) => tab.id === currentId);
    if (index < 0) return;
    this.pickChat(this.target, group[(index + delta + group.length) % group.length].id);
  }

  selectDigit(digit: number) {
    const role = this.agentsFocused;
    if (role) {
      const tab = tabByDigit(agentTabs.in(role), digit);
      if (tab) this.pickAgent(role, tab.id);
      return;
    }
    if (this.onTool) return false;
    const tab = tabByDigit(this.target === "right" ? tabs.right : tabs.center, digit);
    if (tab) this.pickChat(this.target, tab.id);
  }

  moveFocused(delta: number) {
    if (this.agentsFocused) return this.#agentStep(delta, true);
    if (this.onTool) return false;
    const target = this.focusedTab;
    if (!target) return;
    const group = this.target === "right" ? tabs.right : tabs.center;
    const index = group.findIndex((tab) => tab.id === target.id);
    if (index < 0) return;
    tabs.move(target.id, index + delta);
    tabs.commit();
  }

  close(id: string) {
    const shown = id === this.rightTab?.id;
    const next = tabs.close(id);
    if (shown) this.rightTabId = next;
    this.#settleChats();
    this.commit();
  }

  moveToPane(id: string, role: PaneRole) {
    const tab = tabs.list.find((item) => item.id === id);
    if (!tab || tab.pane === role) return;
    const shown = id === this.rightTab?.id;
    const next = tabs.moveToPane(id, role);
    if (role === "right") {
      tabs.picked(id, this.rightTab?.id);
      this.rightTabId = id;
    } else if (shown) this.rightTabId = next;
    this.#bring(role);
    this.#settleChats();
    this.focus(role);
    this.commit();
  }

  dragTab(id: string, role: PaneRole): boolean {
    const pane = tabs.list.find((item) => item.id === id)?.pane ?? null;
    if (pane === role || this.groupAt(role) === null) return false;
    this.moveToPane(id, role);
    return true;
  }

  dragAgentTab(id: string, role: PaneRole): boolean {
    const pane = agentTabs.list.find((item) => item.id === id)?.pane ?? null;
    if (pane === role || !this.shownAt(role) || this.viewAt(role) !== AGENTS) return false;
    agentTabs.moveToPane(id, role);
    this.focus(role);
    return true;
  }

  dropTab() {
    tabs.commit();
  }

  revealSession(session: SessionInfo, environmentId: string | null) {
    const open = tabs.list.find((tab) => tab.sessionId === session.sessionId);
    this.reveal((open ?? this.#openTab(session, environmentId, this.#bring(this.target))).id);
  }

  #openTab(session: SessionInfo, environmentId: string | null, role: PaneRole, background = false) {
    return tabs.openSessionTab(session, environmentId, role, role === "right" ? this.rightTab : tabs.active, background);
  }

  #revealAgent(tab: AgentTab) {
    const role = agentTabs.roleOf(tab);
    agentTabs.select(role, tab.id);
    if (role === "center" && layout.mobile && this.overlaid) this.open = false;
    this.#showAgents(role);
  }

  reveal(id: string) {
    const agent = agentTabs.list.find((item) => item.id === id);
    if (agent) return this.#revealAgent(agent);
    const tab = tabs.list.find((item) => item.id === id);
    if (!tab) return;
    if (tab.pane === "right") {
      this.showTab(id);
      return;
    }
    tabs.select(id);
    if (layout.mobile && this.overlaid) this.open = false;
    this.focus(this.#bring("center"));
    this.commit();
  }

  showTab(id: string) {
    tabs.picked(id, this.rightTab?.id);
    this.rightTabId = id;
    this.focus(this.#bring("right"));
    this.commit();
  }

  newTab(categoryId: string | null = null, at: PaneRole = this.target) {
    const role = this.#bring(at);
    const tab = tabs.newTab(categoryId, role, this.tabAt(role));
    if (role === "right") this.rightTabId = tab.id;
    this.commit();
    return tab;
  }

  openInRight(session: SessionInfo) {
    const environmentId = this.rightTab?.environmentId ?? this.focusedTab?.environmentId ?? null;
    const tab = this.#openTab(session, environmentId, "right");
    this.rightTabId = tab.id;
    this.focus(this.#bring("right"));
    this.commit();
    return tab;
  }

  openSession(session: SessionInfo, at: PaneRole = this.target, background = false) {
    const role = background ? at : this.#bring(at);
    const tab = this.#openTab(session, this.focusedTab?.environmentId ?? null, role, background);
    if (role === "right" && !background) this.rightTabId = tab.id;
    this.commit();
    return tab;
  }

  closeFocused() {
    const agent = this.agentsFocused ? agentTabs.activeIn(this.agentsFocused) : null;
    if (agent) return agentTabs.close(agent.id);
    if (this.onTool) return false;
    if (this.focusedTab) this.close(this.focusedTab.id);
  }

  #scopeAt(role: PaneRole): Pane {
    const shown = this.busyRole === role ? otherPane(role) : role;
    return this.#claims.get(shown) ?? SCOPE[this.viewAt(shown)];
  }

  claimScope(role: PaneRole, scope: Pane) {
    this.#claims.set(role, scope);
    if (this.focused === role) paneFocus.set(this.#scopeAt(role));
    return () => {
      if (this.#claims.get(role) === scope) this.#claims.delete(role);
      if (this.focused === role) paneFocus.set(this.#scopeAt(role));
    };
  }

  focus(role: PaneRole) {
    this.focused = role;
    navigation.besideHeld = role === "right" && this.open;
    paneFocus.set(this.#scopeAt(role));
    this.syncEnvironment();
    tabs.rightFocused = this.focused === "right";
    tabs.rightActiveId = this.#shownRight();
    tabs.syncUrl();
  }

  syncEnvironment() {
    const environmentId = this.contextRole === null ? null : this.environmentAt(this.contextRole);
    if (environmentId && backend.activeId !== environmentId) backend.select(environmentId);
  }

  commit() {
    tabs.rightActiveId = this.#shownRight();
    tabs.commit();
    if (!layout.mobile) this.#wideOpen = this.open;
    settings.rightPane = JSON.stringify({
      open: this.#wideOpen,
      kind: this.kind,
      center: this.centerKind,
      tab: Math.max(
        tabs.right.findIndex((tab) => tab.id === this.rightTabId),
        0,
      ),
    });
  }
}

export const panes = new Panes();
