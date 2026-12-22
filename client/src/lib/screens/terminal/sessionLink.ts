import { securityKeys } from "$lib/data/securityKeys.svelte";
import { NO_LINK, type TerminalHooks, type TerminalLink } from "$lib/data/terminalLink";
import { backend, type Profile } from "$lib/services/backend.svelte";
import { closeTerminal } from "$lib/services/terminalApi";
import { localLink } from "$lib/services/terminalSocket";

const ERROR = "\x1b[31m";
const RESET = "\x1b[0m";

export type OpenedSession = { id: string } | { failure: string | null };

/** A link to a session of its own: opened when it connects and closed with it. */
export const sessionLink = (
  open: (profile: Profile, key: string, size: [number, number]) => Promise<OpenedSession>,
  hooks: TerminalHooks,
  cols: number,
  rows: number,
): TerminalLink => {
  const profile = backend.active;
  const key = securityKeys.keyFor(profile);
  let inner: TerminalLink = NO_LINK;
  let session: string | null = null;
  let disposed = false;
  let size: [number, number] = [cols, rows];

  const start = async () => {
    const opened = await open(profile, key, size);
    if ("failure" in opened) {
      if (opened.failure) hooks.onData(new TextEncoder().encode(`\r\n${ERROR}${opened.failure}${RESET}\r\n`));
      hooks.onStatus("failed");
      return;
    }
    session = opened.id;
    if (disposed) {
      void closeTerminal(session, profile);
      return;
    }
    inner = localLink(session, key, hooks, ...size, profile);
  };

  void start();

  return {
    send: (data) => inner.send(data),
    resize: (nextCols, nextRows) => {
      size = [nextCols, nextRows];
      inner.resize(nextCols, nextRows);
    },
    activate: () => inner.activate(),
    close: () => {
      disposed = true;
      inner.close();
      if (session) void closeTerminal(session, profile);
    },
  };
};
