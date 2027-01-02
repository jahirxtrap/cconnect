import { SvelteMap, SvelteSet } from "svelte/reactivity";
import { toAgentSession, toSessionSupport, type AgentSession, type AgentSessionSupport, type AgentStatus } from "$lib/data/agentModels";
import { rooted } from "$lib/data/rooted.svelte";
import { record, type Wire } from "$lib/data/wire";
import { profileKey, type Profile } from "./backend.svelte";
import { ReconnectingSocket } from "./socket";

const SIGNED_OUT: AgentStatus = "auth";

const folders = new SvelteMap<string, string[]>();

const agentKey = (profile: Profile, agent: string) => JSON.stringify([profileKey(profile), agent]);

export const agentFoldersOf = (profile: Profile, agent: string): string[] => folders.get(agentKey(profile, agent)) ?? [];

export class AgentSessionsWatch {
  sessions = $state.raw<AgentSession[] | null>(null);
  support = $state.raw<AgentSessionSupport | null>(null);
  failed = $state(false);
  signedOut = $state(false);

  readonly removable = $derived(!!this.support && (this.support.delete || !this.support.list));

  readonly key: string;
  #socket: ReconnectingSocket;
  #watchers = 0;

  constructor(
    profile: Profile,
    private readonly agent: string,
    private readonly cwd: string,
  ) {
    this.key = agentKey(profile, agent);
    this.#socket = new ReconnectingSocket(
      "/agents/ws",
      {
        onOpen: () => this.#socket.send({ type: "watch", agent: this.agent, cwd: this.cwd }),
        onMessage: (message) => this.#apply(message),
      },
      () => profile,
    );
  }

  watch(): () => void {
    if (this.#watchers++ === 0) {
      watched.add(this);
      this.#socket.connect();
    }
    return () => {
      if (--this.#watchers > 0) return;
      watched.delete(this);
      this.#socket.close();
    };
  }

  #apply(message: Wire) {
    if (message.agent !== this.agent || message.cwd !== this.cwd) return;
    if (message.type === "activity") {
      const activity = typeof message.activity === "string" ? message.activity : null;
      const terminal = message.terminal === true;
      this.sessions =
        this.sessions?.map((session) =>
          session.sessionId === message.session_id ? { ...session, activity, terminal } : session,
        ) ?? null;
      return;
    }
    if (message.type !== "sessions") return;
    if (Array.isArray(message.folders)) {
      folders.set(this.key, message.folders.filter((folder): folder is string => typeof folder === "string"));
    }
    const listed = Array.isArray(message.sessions) ? (message.sessions as Wire[]) : null;
    this.signedOut = listed === null && message.reason === SIGNED_OUT;
    this.failed = listed === null && !this.signedOut;
    this.sessions = listed?.flatMap((item) => toAgentSession(item) ?? []) ?? null;
    this.support = listed ? toSessionSupport(record(message, "support")) : null;
  }
}

const watches = new Map<string, AgentSessionsWatch>();

const watched = new SvelteSet<AgentSessionsWatch>();

export const listedAgentSession = (profile: Profile, agent: string, sessionId: string): AgentSession | null => {
  const key = agentKey(profile, agent);
  for (const watch of watched) {
    const session = watch.key === key ? watch.sessions?.find((item) => item.sessionId === sessionId) : undefined;
    if (session) return session;
  }
  return null;
};

export const agentSessionsFor = (profile: Profile, agent: string, cwd: string): AgentSessionsWatch => {
  const key = JSON.stringify([profileKey(profile), agent, cwd]);
  const existing = watches.get(key);
  if (existing) return existing;
  const created = rooted(() => new AgentSessionsWatch(profile, agent, cwd)).value;
  watches.set(key, created);
  return created;
};
