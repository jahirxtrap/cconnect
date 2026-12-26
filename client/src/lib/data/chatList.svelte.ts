import { untrack } from "svelte";
import { SvelteMap } from "svelte/reactivity";
import {
  parseCategory,
  parsePlacement,
  parseProject,
  parseSession,
  placementKey,
  type ChatCategory,
  type ChatPlacement,
  type ProjectInfo,
  type SessionInfo,
} from "./models";
import { powerNotice } from "./battery";
import { listSocketPath, parseClients, type ConnectedClient } from "./connectedClients";
import { pluginUpdates } from "./pluginUpdates.svelte";
import { securityKeys } from "./securityKeys.svelte";
import { serverSettings } from "./serverSettings.svelte";
import { settings } from "./settings.svelte";
import { can } from "$lib/platform/appWindow";
import { backend, isConfigured, lockedProjectOf, profileKey, type Profile } from "$lib/services/backend.svelte";
import { parsePluginFinished, parsePluginUpdates } from "$lib/services/claudeApi";
import { createHttp } from "$lib/services/http";
import { notifier } from "$lib/services/notifier.svelte";
import { createSettingsApi, parseSettings, type SettingsSnapshot, type SettingsWire } from "$lib/services/settingsApi";
import { ReconnectingSocket } from "$lib/services/socket";
import { toServerPower, type ServerPower } from "$lib/services/systemApi";

const byLastActive = <T extends { lastActive: number | null }>(items: T[]) =>
  [...items].sort((a, b) => (b.lastActive ?? 0) - (a.lastActive ?? 0));

const forgetListeners = new Set<(sessionId: string) => void>();

export const onSessionForgotten = (listener: (sessionId: string) => void) => {
  forgetListeners.add(listener);
  return () => forgetListeners.delete(listener);
};

export class ChatListStore {
  projects = $state.raw<ProjectInfo[]>([]);

  readonly visibleProjects = $derived(
    this.projects.filter((item) => !settings.hiddenProjects.includes(item.projectKey)),
  );

  sessions = $state.raw<SessionInfo[]>([]);
  clients = $state.raw<ConnectedClient[]>([]);
  clientsLocked = $state(false);
  categories = $state<ChatCategory[]>([]);
  placement = $state<Record<string, ChatPlacement>>({});
  loading = $state(true);
  connected = $state(false);
  drops = $state(0);
  power = $state.raw<ServerPower | null>(null);

  chatOrder = $state("auto");
  defaultCategory = $state("");
  trashEnabled = $state(false);
  settingsReady = $state(false);
  settingsRevision = $state(0);

  simpleMode = $state(false);

  #local = new Set<string>();
  #told = "";
  #offeredKey = "";

  #socket: ReconnectingSocket;
  #settings: ReturnType<typeof createSettingsApi>;
  #profile: Profile;

  constructor(profile: Profile) {
    this.#profile = profile;
    this.#settings = createSettingsApi(createHttp(() => profile));
    void this.#loadSettings();
    this.#socket = new ReconnectingSocket(
      listSocketPath(),
      {
        onOpen: () => {
          this.connected = true;
          this.#told = "";
          this.#offeredKey = "";
          this.tell(presenceFor(profileKey(profile), this));
          this.offerKey();
          linked.set(profileKey(profile), this);
        },
        onMessage: (message) => this.#apply(message),
        onDrop: () => {
          this.connected = false;
          linked.delete(profileKey(profile));
          this.drops++;
          this.clients = [];
          this.clientsLocked = false;
          this.power = null;
          this.sessions = this.sessions.map((item) =>
            item.activity || item.resident
              ? { ...item, activity: null, activitySince: null, awaiting: null, resident: false, kept: false }
              : item,
          );
          if (!this.projects.length && !this.sessions.length) this.loading = true;
        },
        onTap: (sessionId) => {
          const session = this.sessions.find((item) => item.sessionId === sessionId);
          if (session) notifier.reveal(session, profile?.id ?? null);
        },
      },
      () => profile,
      0,
      true,
    );
    this.#socket.describe(profile?.name ?? "");
    this.#socket.connect();
  }

  close() {
    this.#socket.close();
    linked.delete(profileKey(this.#profile));
  }

  read(sessionId: string) {
    this.#socket.send({ type: NOTIFICATION_READ, session_id: sessionId });
  }

  tell(presence: Presence) {
    const told = JSON.stringify(presence);
    if (!can.services || told === this.#told) return;
    this.#told = told;
    this.#socket.send({ type: PRESENCE, ...presence });
  }

  offerKey() {
    const key = securityKeys.keyFor(this.#profile);
    if (key === this.#offeredKey) return;
    this.#offeredKey = key;
    this.#socket.send({ type: KEY, key });
  }

  async #loadSettings() {
    const snapshot = await this.#settings.get();
    if (snapshot) this.applySettings(snapshot);
    this.settingsReady = true;
  }

  applySettings(snapshot: SettingsSnapshot) {
    this.chatOrder = snapshot.chatOrder;
    this.simpleMode = snapshot.simpleMode;
    this.defaultCategory = snapshot.defaultCategory;
    this.trashEnabled = snapshot.trashEnabled;
  }

  sessionsOf(projectKey: string | null): SessionInfo[] {
    if (projectKey) return this.sessions.filter((session) => session.projectKey === projectKey);
    const hidden = settings.hiddenProjects;
    if (!hidden.length) return this.sessions;
    return this.sessions.filter((session) => !hidden.includes(session.projectKey ?? ""));
  }

  upsertSession(session: SessionInfo, local = false) {
    if (!session.sessionId) return;
    if (local) this.#local.add(session.sessionId);
    else this.#local.delete(session.sessionId);
    this.sessions = byLastActive([
      ...this.sessions.filter((item) => item.sessionId !== session.sessionId),
      session,
    ]);
  }

  isLocal(sessionId: string): boolean {
    return this.#local.has(sessionId);
  }

  removeSession(sessionId: string) {
    this.#local.delete(sessionId);
    this.sessions = this.sessions.filter((item) => item.sessionId !== sessionId);
    this.removePlacement(sessionId);
  }

  forgetSession(sessionId: string) {
    this.removeSession(sessionId);
    for (const listener of forgetListeners) listener(sessionId);
  }

  upsertCategory(category: ChatCategory) {
    if (!category.id) return;
    this.categories = [...this.categories.filter((item) => item.id !== category.id), category].sort(
      (a, b) => a.position - b.position,
    );
  }

  moveCategory(categoryId: string, index: number) {
    const from = this.categories.findIndex((item) => item.id === categoryId);
    if (from < 0) return;
    const target = Math.max(0, Math.min(index, this.categories.length - 1));
    if (target === from) return;
    const positions = this.categories.map((item) => item.position).sort((a, b) => a - b);
    const reordered = [...this.categories];
    const [moved] = reordered.splice(from, 1);
    reordered.splice(target, 0, moved);
    this.categories = reordered.map((item, slot) => ({ ...item, position: positions[slot] }));
  }

  removeCategory(categoryId: string) {
    this.categories = this.categories.filter((item) => item.id !== categoryId);
    this.placement = Object.fromEntries(
      Object.entries(this.placement).map(([key, item]) =>
        item.categoryId === categoryId ? [key, { ...item, categoryId: null }] : [key, item],
      ),
    );
  }

  upsertPlacement(item: ChatPlacement) {
    if (!item.sessionId) return;
    this.placement = { ...this.placement, [placementKey(item.agent, item.sessionId)]: item };
  }

  movePlacement(
    agent: string | null,
    sessionId: string,
    categoryId: string | null,
    index: number | null,
    order: string[],
  ) {
    const siblings = order.filter((id) => id !== sessionId);
    const positions = siblings.map((id) => this.placement[placementKey(agent, id)]?.position ?? 0);
    const spot = index === null ? positions.length : Math.max(0, Math.min(index, positions.length));
    const previous = spot > 0 ? positions[spot - 1] : null;
    const following = spot < positions.length ? positions[spot] : null;
    const position =
      previous === null && following === null ? 0
      : previous === null ? following! - 1024
      : following === null ? previous + 1024
      : (previous + following) / 2;
    this.upsertPlacement({ sessionId, categoryId, position, agent });
  }

  removePlacement(key: string) {
    const { [key]: _gone, ...rest } = this.placement;
    this.placement = rest;
  }

  upsertProject(project: ProjectInfo) {
    if (!project.projectKey) return;
    this.projects = byLastActive([
      ...this.projects.filter((item) => item.projectKey !== project.projectKey),
      project,
    ]);
  }

  forgetProject(projectKey: string) {
    for (const session of this.sessions.filter((item) => item.projectKey === projectKey)) {
      this.forgetSession(session.sessionId);
    }
    this.projects = this.projects.filter((item) => item.projectKey !== projectKey);
  }

  #apply(message: Record<string, unknown>) {
    switch (message.type) {
      case "snapshot":
        this.projects = byLastActive(((message.projects as Record<string, unknown>[]) ?? []).map(parseProject));
        this.sessions = byLastActive(((message.sessions as Record<string, unknown>[]) ?? []).map(parseSession));
        this.categories = ((message.categories as Record<string, unknown>[]) ?? [])
          .map(parseCategory)
          .sort((a, b) => a.position - b.position);
        this.placement = Object.fromEntries(
          [
            ...((message.placement as Record<string, unknown>[]) ?? []),
            ...((message.agent_placement as Record<string, unknown>[]) ?? []),
          ]
            .map(parsePlacement)
            .map((item) => [placementKey(item.agent, item.sessionId), item]),
        );
        this.loading = false;
        break;
      case "category_changed":
        this.upsertCategory(parseCategory((message.category as Record<string, unknown>) ?? {}));
        break;
      case "category_removed":
        this.removeCategory(message.category_id as string);
        break;
      case "placement_changed":
      case "agent_placement_changed":
        this.upsertPlacement(parsePlacement((message.placement as Record<string, unknown>) ?? {}));
        break;
      case "placement_removed":
        this.removePlacement(message.session_id as string);
        break;
      case "agent_placement_removed":
        this.removePlacement(placementKey(message.agent as string, message.session_id as string));
        break;
      case "session_changed":
        this.upsertSession(parseSession((message.session as Record<string, unknown>) ?? {}));
        break;
      case "session_removed":
        this.forgetSession(message.session_id as string);
        break;
      case "project_changed":
        this.upsertProject(parseProject((message.project as Record<string, unknown>) ?? {}));
        break;
      case "project_removed":
        this.forgetProject(message.project_key as string);
        break;
      case "settings_changed": {
        const snapshot = parseSettings((message.settings as SettingsWire) ?? {});
        this.applySettings(snapshot);
        serverSettings.adopt(this.#profile, snapshot);
        this.settingsRevision += 1;
        break;
      }
      case "plugin_updates":
        pluginUpdates.adopt(this.#profile, parsePluginUpdates(message.updates), parsePluginFinished(message.finished));
        pluginUpdates.adoptMarkets(this.#profile, parsePluginUpdates(message.marketplace_updates));
        break;
      case "clients":
        this.clients = parseClients(message.clients);
        this.clientsLocked = message.locked === true;
        break;
      case "power": {
        const next = toServerPower(message.battery as Record<string, unknown> | null);
        const notice = powerNotice(this.power, next, this.#profile?.name ?? "");
        this.power = next;
        if (notice) void notifier.notify(notice.title, notice.body);
        break;
      }
      case "notification": {
        if (!settings.notifyClaude) break;
        const session = this.sessions.find((item) => item.sessionId === message.session_id) ?? null;
        void notifier.deliver(message.title as string, message.text as string, session, this.#profile?.id ?? null);
        break;
      }
      case NOTIFICATION_READ:
        notifier.withdraw(message.session_id as string);
        break;
    }
  }
}

const stores = new Map<string, ChatListStore>();
const linked = new SvelteMap<string, ChatListStore>();
const holders = new SvelteMap<string, number>();
const PRESENCE = "presence";
const KEY = "key";
const NOTIFICATION_READ = "notification_read";

export interface ChatActivity {
  chats: number;
  working: number;
  models: string[];
}

interface Presence extends Partial<ChatActivity> {
  environment: string | null;
  project: string | null;
  simple: boolean;
}

let activityOf = $state.raw<((key: string) => ChatActivity) | null>(null);

export const followActivity = (source: (key: string) => ChatActivity) => {
  activityOf = source;
};

const locks = () => ({
  environment: settings.environmentLocked ? (backend.active?.name ?? null) : null,
  projects: new Map(backend.environments.map((profile) => [profileKey(profile), lockedProjectOf(profile) || null])),
});

const presenceFor = (key: string, list: ChatListStore, now = locks()): Presence => ({
  environment: now.environment,
  project: now.projects.get(key) ?? null,
  simple: settings.visibility.simple ?? list.simpleMode,
  ...activityOf?.(key),
});

$effect.root(() => {
  $effect(() => {
    const now = locks();
    for (const [key, list] of linked) list.tell(presenceFor(key, list, now));
  });
  $effect(() => {
    for (const list of linked.values()) list.offerKey();
  });
  $effect(() => {
    const saved = new Set(backend.environments.map(profileKey));
    const active = profileKey(backend.active);
    for (const [key, list] of stores) {
      if (saved.has(key) && (key === active || (holders.get(key) ?? 0) > 0)) continue;
      list.close();
      stores.delete(key);
    }
  });
});

export const holdChatList = (profile: Profile): (() => void) => {
  if (!isConfigured(profile)) return () => {};
  const key = profileKey(profile);
  untrack(() => holders.set(key, (holders.get(key) ?? 0) + 1));
  return () =>
    untrack(() => {
      const left = (holders.get(key) ?? 1) - 1;
      if (left > 0) holders.set(key, left);
      else holders.delete(key);
    });
};

/** The list of an environment while something holds it, null when nothing keeps it connected. */
export const heldChatList = (profile: Profile): ChatListStore | null =>
  holders.has(profileKey(profile)) ? chatListFor(profile) : null;

export const openChatList = (profile: Profile): ChatListStore | null =>
  isConfigured(profile) ? (stores.get(profileKey(profile)) ?? null) : null;

export const chatListFor = (profile: Profile): ChatListStore | null => {
  if (!isConfigured(profile)) return null;
  const key = profileKey(profile);
  const existing = stores.get(key);
  if (existing) return existing;
  const created = new ChatListStore(profile);
  stores.set(key, created);
  return created;
};
