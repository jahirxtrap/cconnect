import { connectionFailureText, type ServerSshHost } from "$lib/data/connectionModels";
import type { TerminalHooks, TerminalLink } from "$lib/data/terminalLink";
import { t } from "$lib/i18n/index.svelte";
import type { Profile } from "$lib/services/backend.svelte";
import { connections } from "$lib/services/connections.svelte";
import { sessionLink } from "./sessionLink";

const ENTER = "\r";
const ESCAPE = "\x1b";
const WARNING = "\x1b[33m";
const RESET = "\x1b[0m";

export const serverSshLink = (
  profile: Profile,
  host: ServerSshHost,
  hooks: TerminalHooks,
  cols: number,
  rows: number,
): TerminalLink => {
  const encoder = new TextEncoder();
  const decoder = new TextDecoder();
  let disposed = false;
  let answer: ((trusted: boolean) => void) | null = null;

  const trusted = (fingerprint: string) =>
    new Promise<boolean>((resolve) => {
      const asked = `\r\n${WARNING}${t("SSH_KEY_CHANGED", host.host, fingerprint)}${RESET}\r\n${t("SSH_KEY_TRUST")}\r\n`;
      hooks.onData(encoder.encode(asked));
      answer = (accepted) => {
        answer = null;
        resolve(accepted);
      };
    });

  const link = sessionLink(
    profile,
    async (_key, size) => {
      const opened = await connections.openTerminal(
        profile,
        host,
        size,
        async (fingerprint) => (await trusted(fingerprint)) && !disposed,
      );
      if (!opened) return { failure: null };
      return opened.ok ? opened.value : { failure: connectionFailureText(opened.failure, host.host) };
    },
    hooks,
    cols,
    rows,
  );

  return {
    ...link,
    send: (data) => {
      if (!answer) {
        link.send(data);
        return;
      }
      const typed = decoder.decode(data);
      if (typed.includes(ENTER)) answer(true);
      else if (typed.includes(ESCAPE)) answer(false);
    },
    close: () => {
      disposed = true;
      answer?.(false);
      link.close();
    },
  };
};
