import type { ChatState } from "$lib/screens/chat/state.svelte";
import type { Profile } from "$lib/services/backend.svelte";
import { closeTerminal, openChatTerminal, type ChatTerminalInfo } from "$lib/services/terminalApi";
import { localLink } from "$lib/services/terminalSocket";
import { uploadForTerminal } from "$lib/services/uploadApi";
import { CLIENT_CAPABILITIES } from "./clientCapabilities";
import { keyRefused, type KeyGate } from "./keyGate.svelte";
import { securityKeys } from "./securityKeys.svelte";
import type { TerminalConnector, TerminalStatus } from "./terminalLink";

export interface ChatTerminal {
  info: ChatTerminalInfo;
  requested: string | null;
  connect: TerminalConnector;
  upload: (file: File) => Promise<string | null>;
  profile: Profile;
}

export type ChatTerminalProblem = "locked" | "failed" | "ended";

interface Problem {
  kind: ChatTerminalProblem;
  session: string | null;
}

class ChatTerminals {
  #held = $state<Record<string, ChatTerminal>>({});
  #problems = $state<Record<string, Problem>>({});
  #opening = new Set<string>();
  #linked = new Set<string>();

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
    const slot = `${tabId}:${requested}`;
    if (this.#held[tabId] || this.#opening.has(slot)) return;
    this.#opening.add(slot);
    const profile = chat.environment;
    const result = await gate.run((key) =>
      openChatTerminal(profile, key, {
        session: requested,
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
      }),
    );
    this.#opening.delete(slot);
    const info = result.ok ? result.data : null;
    if (chat.sessionId !== requested || this.#held[tabId]) {
      if (info) void this.#release(info.id, profile);
      return;
    }
    if (!info) {
      this.#problems = { ...this.#problems, [tabId]: { kind: keyRefused(result) ? "locked" : "failed", session: requested } };
      return;
    }
    const key = securityKeys.keyFor(profile);
    this.retry(tabId);
    this.#held = {
      ...this.#held,
      [tabId]: {
        info,
        requested,
        profile,
        connect: (hooks, width, height) => localLink(info.id, key, hooks, width, height, profile),
        upload: (file) => uploadForTerminal(file, profile, chat.uploadDir),
      },
    };
  }

  serves(tabId: string, session: string | null) {
    const held = this.#held[tabId];
    return !held || held.requested === session || held.info.session === session;
  }

  adopt(tabId: string) {
    const held = this.#held[tabId];
    if (held && held.requested !== held.info.session) this.#held = { ...this.#held, [tabId]: { ...held, requested: held.info.session } };
  }

  retry(tabId: string) {
    const { [tabId]: _cleared, ...problems } = this.#problems;
    this.#problems = problems;
  }

  report(tabId: string, status: TerminalStatus) {
    if (status === "connected") this.#linked.add(tabId);
    else if (status === "closed") this.#stop(tabId, "ended");
    else if (status === "failed" && this.#linked.has(tabId)) this.#forget(tabId);
    else if (status === "failed") this.#stop(tabId, "failed");
  }

  #stop(tabId: string, kind: ChatTerminalProblem) {
    const held = this.#held[tabId];
    if (!held) return;
    this.#forget(tabId);
    this.#problems = { ...this.#problems, [tabId]: { kind, session: held.requested } };
  }

  detach(tabId: string) {
    this.#forget(tabId);
  }

  async close(tabId: string) {
    const held = this.#held[tabId];
    if (!held) return;
    this.#forget(tabId);
    await this.#release(held.info.id, held.profile);
  }

  async keepOnly(tabIds: ReadonlySet<string>, stop: boolean) {
    const dropped = Object.keys(this.#held).filter((tabId) => !tabIds.has(tabId));
    if (stop) await Promise.all(dropped.map((tabId) => this.close(tabId)));
    else dropped.forEach((tabId) => this.detach(tabId));
  }

  #forget(tabId: string) {
    this.#linked.delete(tabId);
    const { [tabId]: _gone, ...held } = this.#held;
    this.#held = held;
  }

  async #release(id: string, profile: Profile) {
    if (!Object.values(this.#held).some((other) => other.info.id === id)) await closeTerminal(id, profile);
  }
}

export const chatTerminals = new ChatTerminals();
