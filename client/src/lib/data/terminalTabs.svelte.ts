import { programName } from "$lib/design/shellIcons";
import { backend } from "$lib/services/backend.svelte";
import { connections } from "$lib/services/connections.svelte";
import {
  closeTerminal,
  listTerminals,
  openTerminal,
  type PtyInfo,
  type TerminalInfo,
} from "$lib/services/terminalApi";
import { localLink } from "$lib/services/terminalSocket";
import type { ServerSshHost } from "./connectionModels";
import type { KeyGate } from "./keyGate.svelte";
import { securityKeys } from "./securityKeys.svelte";
import { tabByDigit, TabOpeners } from "./tabOpeners";
import type { TerminalConnector } from "./terminalLink";

export interface TerminalTab {
  id: string;
  title: string;
  local: boolean;
  pty?: PtyInfo | null;
  shell?: string | null;
  os?: string | null;
  reported?: string | null;
  environment: string | null;
}

const NEW_COLS = 80;
const NEW_ROWS = 24;
const RUNNING_COMMAND = /^[a-z]:\\.+?\.exe - (.+)$/i;
const PATH_LIKE = /^(?:[a-z]:)?[\\/]/i;

const reportedTitle = (raw: string, shell: string | null | undefined): string | null => {
  const title = raw.trim();
  const command = RUNNING_COMMAND.exec(title);
  if (command) return command[1].trim();
  if (!PATH_LIKE.test(title)) return title || null;
  const name = programName(title);
  return name === programName(shell) ? null : name;
};

const connectors = new Map<string, TerminalConnector>();

class TerminalTabs {
  #items = $state<TerminalTab[]>([]);
  #activeId = $state<string | null>(null);
  readonly #openers = new TabOpeners();

  readonly environment = $derived(backend.active?.id ?? "");
  readonly items = $derived(this.#items.filter((tab) => this.#reachable(tab)));
  readonly activeId = $derived(
    this.items.some((tab) => tab.id === this.#activeId) ? this.#activeId : (this.items[0]?.id ?? null),
  );

  connectorOf(id: string) {
    const tab = this.#find(id);
    return tab ? (connectors.get(this.#key(tab)) ?? null) : null;
  }

  open(tab: Omit<TerminalTab, "environment">, connect: TerminalConnector) {
    const opened = { ...tab, environment: tab.local ? this.environment : null };
    const key = this.#key(opened);
    if (!connectors.has(key)) connectors.set(key, connect);
    if (this.#find(opened.id)) return this.select(opened.id);
    this.#items = this.#openers.add(this.#items, opened, this.#find(this.activeId), "blank");
    this.#activeId = opened.id;
  }

  openLocal(session: TerminalInfo) {
    const key = securityKeys.current;
    this.open(
      { id: session.id, title: session.title, local: true, pty: session.pty, shell: session.shell },
      (hooks, cols, rows) => localLink(session.id, key, hooks, cols, rows),
    );
  }

  titleOf(tab: TerminalTab) {
    return (tab.reported && reportedTitle(tab.reported, tab.local ? tab.shell : null)) || tab.title;
  }

  report(id: string, title: string) {
    this.#items = this.#items.map((tab) => (tab.id === id ? { ...tab, reported: title } : tab));
  }

  async create(cwd: string[], gate: KeyGate) {
    const profile = backend.active;
    const created = await gate.run((key) => openTerminal(profile, key, { cwd, cols: NEW_COLS, rows: NEW_ROWS }), profile);
    if (created.data) this.openLocal(created.data);
    return created;
  }

  async openHost(host: ServerSshHost, trusted: (fingerprint: string) => Promise<boolean>, gate: KeyGate) {
    const opened = await connections.openTerminal(backend.active, host, [NEW_COLS, NEW_ROWS], trusted, gate);
    if (opened?.ok) this.openLocal(opened.value);
    return opened;
  }

  sync(sessions: TerminalInfo[]) {
    const environment = this.environment;
    const alive = new Set(sessions.filter((session) => session.alive).map((session) => session.id));
    const kept = this.#items.filter(
      (tab) => !tab.local || tab.environment !== environment || alive.has(tab.id),
    );
    const known = new Set(kept.filter((tab) => tab.environment === environment).map((tab) => tab.id));
    for (const session of sessions) {
      if (!session.alive || known.has(session.id)) continue;
      const tab = {
        id: session.id,
        title: session.title,
        local: true,
        pty: session.pty,
        shell: session.shell,
        environment,
      };
      kept.push(tab);
      connectors.set(this.#key(tab), (hooks, cols, rows) =>
        localLink(session.id, securityKeys.current, hooks, cols, rows),
      );
    }
    if (kept.length === this.#items.length) return;
    this.#items = kept;
  }

  select(id: string) {
    this.#openers.picked(id, this.activeId);
    this.#activeId = id;
  }

  step(delta: number) {
    const shown = this.items;
    if (shown.length < 2) return;
    const from = shown.findIndex((tab) => tab.id === this.activeId);
    this.select(shown[(from + delta + shown.length) % shown.length].id);
  }

  selectDigit(digit: number) {
    const tab = tabByDigit(this.items, digit);
    if (tab) this.select(tab.id);
  }

  move(id: string, index: number) {
    const shown = this.items;
    const from = shown.findIndex((tab) => tab.id === id);
    if (from < 0 || index < 0 || index >= shown.length) return;
    const reordered = [...shown];
    reordered.splice(index, 0, ...reordered.splice(from, 1));
    this.#items = [...this.#items.filter((tab) => !this.#reachable(tab)), ...reordered];
  }

  has(id: string) {
    return this.items.some((tab) => tab.id === id);
  }

  async needsConfirm(tab: TerminalTab) {
    if (!tab.local) return false;
    const listed = await listTerminals();
    return listed?.find((session) => session.id === tab.id)?.busy ?? false;
  }

  async drop(tab: TerminalTab) {
    this.close(tab.id);
    if (tab.local) await closeTerminal(tab.id);
  }

  close(id: string) {
    const tab = this.#find(id);
    if (!tab) return;
    const shown = this.activeId === id;
    const next = this.#openers.after(id, this.items);
    connectors.delete(this.#key(tab));
    this.#items = this.#items.filter((item) => item !== tab);
    if (shown) this.#activeId = next;
  }

  #reachable(tab: TerminalTab) {
    return tab.environment === null || tab.environment === this.environment;
  }

  #find(id: string | null) {
    return this.items.find((tab) => tab.id === id) ?? null;
  }

  #key(tab: TerminalTab) {
    return tab.environment === null ? tab.id : `${tab.environment}:${tab.id}`;
  }
}

export const terminalTabs = new TerminalTabs();
