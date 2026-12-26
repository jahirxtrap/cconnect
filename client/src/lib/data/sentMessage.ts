import { t } from "$lib/i18n/index.svelte";
import { joined } from "./format";
import { flag, record, strings, text, type Wire } from "./wire";

export interface SentMessage {
  to: string | null;
  agent: boolean;
  fresh: boolean;
  server: string | null;
  text: string;
  files: string[];
}

export const sentMessageOf = (raw: Wire): SentMessage | null => {
  const sent = record(raw, "sent");
  const said = text(sent, "text");
  if (said === null) return null;
  return {
    to: text(sent, "to"),
    agent: flag(sent, "agent"),
    fresh: flag(sent, "new"),
    server: text(sent, "server"),
    text: said,
    files: strings(sent, "files"),
  };
};

export const receiverName = ({ to, agent, fresh, server }: SentMessage, unknown: string): string =>
  joined(to ?? (agent ? t("AGENT") : fresh ? t("NEW_CHAT") : unknown), server);
