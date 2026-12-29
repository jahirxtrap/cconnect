import { t } from "$lib/i18n/index.svelte";
import { platformName } from "$lib/platform";
import type { LocalFile } from "$lib/platform/deviceFile";
import type { ChatState, ListedEntry } from "$lib/screens/chat/state.svelte";
import type { Profile } from "$lib/services/backend.svelte";
import { AWAITING_TITLES, notifier } from "$lib/services/notifier.svelte";
import { closeTerminal, openChatTerminal, type ChatTerminalInfo } from "$lib/services/terminalApi";
import { localLink } from "$lib/services/terminalSocket";
import { uploadForTerminal } from "$lib/services/uploadApi";
import { chatListFor } from "./chatList.svelte";
import { CLIENT_CAPABILITIES } from "./clientCapabilities";
import { keyRefused, type KeyGate } from "./keyGate.svelte";
import { BACKGROUND_ACTIVITY, isBusyActivity } from "./models";
import { restoredTabs } from "./restoredTabs";
import { securityKeys } from "./securityKeys.svelte";
import { settings, type ChatTerminalScreen } from "./settings.svelte";
import type { TerminalConnector, TerminalGeneration, TerminalStatus } from "./terminalLink";

export interface ChatTerminal {
  info: ChatTerminalInfo;
  requested: string | null;
  agent: string | null;
  screen: ChatTerminalScreen;
  connect: TerminalConnector;
  upload: (file: LocalFile) => Promise<string | null>;
  profile: Profile;
}

export type ChatTerminalProblem = "locked" | "failed" | "ended" | "offline" | "busy";

export const RETRIED: readonly ChatTerminalProblem[] = ["offline", "failed"];

const WAITING = "waiting";
const DEFAULT_AWAITING = "permission";
const UNREACHABLE = 0;
const BUSY = 409;

const working = (activity: string | null) => isBusyActivity(activity) && activity !== WAITING;

interface Problem {
  kind: ChatTerminalProblem;
  session: string | null;
  drops: number;
  listed: boolean;
  activity: string | null;
}

class ChatTerminals {
  #held = $state<Record<string, ChatTerminal>>({});
  #problems = $state<Record<string, Problem>>({});
  #opening = new Set<string>();
  #linked = new Set<string>();
  #activities = new Map<string, string | null>();
  #patient = new Map<string, string | null>();
  #reopening = new Set<string>();

  of(tabId: string): ChatTerminal | null {
    return this.#held[tabId] ?? null;
  }

  problemOf(tabId: string, session: string | null): ChatTerminalProblem | null {
    const problem = this.#problems[tabId];
    return problem && problem.session === session ? problem.kind : null;
  }

  get tabIds(): string[] {
    return Object.keys(this.#held);
  }

  async open(tabId: string, chat: ChatState, title: string | null, gate: KeyGate, cols: number, rows: number) {
    const requested = chat.sessionId;
    const agent = chat.agent;
    const slot = `${tabId}:${agent}:${requested}`;
    if (this.#held[tabId] || this.#opening.has(slot)) return;
    this.#opening.add(slot);
    if (restoredTabs.has(tabId)) {
      this.#patient.set(tabId, restoredTabs.get(tabId) ?? null);
      restoredTabs.delete(tabId);
    }
    const take = !this.#patient.has(tabId) || this.#patient.get(tabId) !== requested;
    const profile = chat.environment;
    const screen = settings.chatTerminalScreen;
    const result = await gate.run((key) =>
      openChatTerminal(profile, key, {
        session: requested,
        agent,
        cwd: chat.cwd,
        account: chat.effectiveAccount,
        model: chat.effectiveModel,
        effort: chat.effectiveEffort,
        ultracode: chat.effectiveUltracode,
        permission_mode: chat.effectivePermissionMode,
        capabilities: CLIENT_CAPABILITIES,
        title,
        cols,
        rows,
        screen,
        take,
      }),
      profile,
    );
    this.#opening.delete(slot);
    const info = result.ok ? result.data : null;
    if (chat.sessionId !== requested || chat.agent !== agent || this.#held[tabId]) {
      if (info) void this.#release(info.id, profile);
      return;
    }
    if (!info) {
      const refused = keyRefused(result) ? "locked" : result.status === BUSY ? "busy" : null;
      const kind = refused ?? (result.status === UNREACHABLE ? "offline" : "failed");
      this.#fail(tabId, kind, requested, profile, chat.listedEntry?.activity ?? null);
      return;
    }
    const key = securityKeys.keyFor(profile);
    this.#patient.delete(tabId);
    this.#clear(tabId);
    this.#held = {
      ...this.#held,
      [tabId]: {
        info,
        requested,
        agent,
        screen,
        profile,
        connect: (hooks, width, height) =>
          localLink(
            info.id,
            key,
            {
              ...hooks,
              onSession: (session) => this.#learned(tabId, info.id, session),
              onGeneration: (generation) => this.#tuned(tabId, info.id, chat, generation),
            },
            width,
            height,
            profile,
          ),
        upload: (file) => uploadForTerminal(file, profile, chat.uploadDir),
      },
    };
  }

  #learned(tabId: string, terminalId: string, session: string) {
    const held = this.#held[tabId];
    if (held && held.info.id === terminalId && held.info.session !== session) {
      this.#held = { ...this.#held, [tabId]: { ...held, info: { ...held.info, session } } };
    }
  }

  #tuned(tabId: string, terminalId: string, chat: ChatState, { reopen, ...generation }: TerminalGeneration) {
    chat.adoptGeneration(generation);
    if (reopen) void this.#reopen(tabId, terminalId);
  }

  async #reopen(tabId: string, terminalId: string) {
    const held = this.#held[tabId];
    if (!held || held.info.id !== terminalId || this.#reopening.has(tabId)) return;
    this.#reopening.add(tabId);
    await closeTerminal(terminalId, held.profile);
    this.#reopening.delete(tabId);
    if (this.#held[tabId]?.info.id === terminalId) this.#forget(tabId);
  }

  outdated(tabId: string, activity: string | null): boolean {
    const held = this.#held[tabId];
    return !!held && held.screen !== settings.chatTerminalScreen && !isBusyActivity(activity) && activity !== BACKGROUND_ACTIVITY;
  }

  restart(tabId: string) {
    const held = this.#held[tabId];
    if (held) void this.#reopen(tabId, held.info.id);
  }

  serves(tabId: string, session: string | null, agent: string | null) {
    const held = this.#held[tabId];
    return !held || (held.agent === agent && (held.requested === session || held.info.session === session));
  }

  adopt(tabId: string) {
    const held = this.#held[tabId];
    if (held && held.requested !== held.info.session) this.#held = { ...this.#held, [tabId]: { ...held, requested: held.info.session } };
  }

  waitFor(tabs: { id: string; sessionId: string | null }[]) {
    for (const tab of tabs) if (!this.#held[tab.id]) this.#patient.set(tab.id, tab.sessionId);
  }

  retry(tabId: string, take = false) {
    const problem = this.#problems[tabId];
    if (take) this.#patient.delete(tabId);
    else if (problem) this.#patient.set(tabId, problem.session);
    this.#clear(tabId);
  }

  #clear(tabId: string) {
    const { [tabId]: _cleared, ...problems } = this.#problems;
    this.#problems = problems;
  }

  reconnected(tabId: string, profile: Profile): boolean {
    const problem = this.#problems[tabId];
    const list = chatListFor(profile);
    return !!problem && RETRIED.includes(problem.kind) && !!list?.connected && (list.drops > problem.drops || !problem.listed);
  }

  freed(tabId: string, activity: string | null): boolean {
    const problem = this.#problems[tabId];
    return problem?.kind === "busy" && activity !== problem.activity && !isBusyActivity(activity);
  }

  #fail(tabId: string, kind: ChatTerminalProblem, session: string | null, profile: Profile, activity: string | null = null) {
    const list = chatListFor(profile);
    this.#problems = { ...this.#problems, [tabId]: { kind, session, drops: list?.drops ?? 0, listed: !!list?.connected, activity } };
  }

  report(tabId: string, status: TerminalStatus) {
    if (this.#reopening.has(tabId)) return;
    const held = this.#held[tabId];
    if (status === "connected") this.#linked.add(tabId);
    else if (status === "closed") this.#stop(tabId, "ended");
    else if (status === "failed" && this.#linked.has(tabId) && held) {
      this.#patient.set(tabId, held.requested);
      this.#forget(tabId);
    } else if (status === "failed") this.#stop(tabId, "failed");
  }

  #stop(tabId: string, kind: ChatTerminalProblem) {
    const held = this.#held[tabId];
    if (!held) return;
    this.#forget(tabId);
    this.#fail(tabId, kind, held.requested, held.profile);
  }

  detach(tabId: string) {
    this.#forget(tabId);
  }

  async end(tabId: string) {
    const held = this.#held[tabId];
    if (!held) return;
    this.#stop(tabId, "ended");
    await this.#release(held.info.id, held.profile);
  }

  announce(tabId: string, chat: ChatState, listed: ListedEntry | null) {
    const now = listed?.activity ?? null;
    const before = this.#activities.get(tabId) ?? null;
    this.#activities.set(tabId, now);
    if (platformName() === "android" || now === before) return;
    const body = listed?.label ?? null;
    if (now === WAITING && settings.notifyInteraction) {
      const awaiting = (listed?.awaiting ?? DEFAULT_AWAITING) as keyof typeof AWAITING_TITLES;
      void notifier.notify(t(AWAITING_TITLES[awaiting] ?? AWAITING_TITLES[DEFAULT_AWAITING], chat.assistantName), body, chat, []);
    } else if (working(before) && !isBusyActivity(now) && settings.notifyTaskDone) {
      void notifier.notify(t("NOTIF_TASK_DONE", chat.assistantName), body, chat);
    }
  }

  keepOnly(tabIds: ReadonlySet<string>) {
    Object.keys(this.#held)
      .filter((tabId) => !tabIds.has(tabId))
      .forEach((tabId) => this.detach(tabId));
  }

  #forget(tabId: string) {
    this.#linked.delete(tabId);
    this.#activities.delete(tabId);
    const { [tabId]: _gone, ...held } = this.#held;
    this.#held = held;
  }

  async #release(id: string, profile: Profile) {
    if (!Object.values(this.#held).some((other) => other.info.id === id)) await closeTerminal(id, profile);
  }
}

export const chatTerminals = new ChatTerminals();
