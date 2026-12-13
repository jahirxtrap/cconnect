import { connectionFailureText, type ServerSshHost } from "$lib/data/connectionModels";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import { NO_LINK, type TerminalHooks, type TerminalLink } from "$lib/data/terminalLink";
import { t } from "$lib/i18n/index.svelte";
import { backend } from "$lib/services/backend.svelte";
import { connections } from "$lib/services/connections.svelte";
import { closeTerminal } from "$lib/services/terminalApi";
import { localLink } from "$lib/services/terminalSocket";

const ENTER = "\r";
const ESCAPE = "\x1b";
const WARNING = "\x1b[33m";
const ERROR = "\x1b[31m";
const RESET = "\x1b[0m";

export const serverSshLink = (host: ServerSshHost, hooks: TerminalHooks, cols: number, rows: number): TerminalLink => {
  const profile = backend.active;
  const key = securityKeys.keyFor(profile);
  const encoder = new TextEncoder();
  const decoder = new TextDecoder();
  let inner: TerminalLink = NO_LINK;
  let session: string | null = null;
  let disposed = false;
  let size: [number, number] = [cols, rows];
  let answer: ((trusted: boolean) => void) | null = null;

  const write = (text: string) => hooks.onData(encoder.encode(text));

  const trusted = (fingerprint: string) =>
    new Promise<boolean>((resolve) => {
      write(`\r\n${WARNING}${t("SSH_KEY_CHANGED", host.host, fingerprint)}${RESET}\r\n${t("SSH_KEY_TRUST")}\r\n`);
      answer = (accepted) => {
        answer = null;
        resolve(accepted);
      };
    });

  const failed = (text: string) => {
    write(`\r\n${ERROR}${text}${RESET}\r\n`);
    hooks.onStatus("failed");
  };

  const start = async () => {
    const opened = await connections.openTerminal(
      profile,
      host,
      size,
      async (fingerprint) => (await trusted(fingerprint)) && !disposed,
    );
    if (!opened) {
      hooks.onStatus("failed");
      return;
    }
    if (!opened.ok) {
      failed(connectionFailureText(opened.failure, host.host));
      return;
    }
    session = opened.value.id;
    if (disposed) {
      void closeTerminal(session, profile);
      return;
    }
    inner = localLink(session, key, hooks, ...size, profile);
  };

  void start();

  return {
    send: (data) => {
      if (!answer) {
        inner.send(data);
        return;
      }
      const typed = decoder.decode(data);
      if (typed.includes(ENTER)) answer(true);
      else if (typed.includes(ESCAPE)) answer(false);
    },
    resize: (nextCols, nextRows) => {
      size = [nextCols, nextRows];
      inner.resize(nextCols, nextRows);
    },
    activate: () => inner.activate(),
    close: () => {
      disposed = true;
      answer?.(false);
      inner.close();
      if (session) void closeTerminal(session, profile);
    },
  };
};
