import { panes } from "$lib/screens/chat/panes.svelte";

interface Drafting {
  draft: string;
  pendingInput: string | null;
}

const AT_TOKEN = /(?:^|\s)@([\w:.@-]*)$/;
const PLAIN_NAME = /^[\w:.@-]+$/;
const AGENT_PREFIX = /^agent-/;

export const mentionIn = (chat: Drafting, ...paths: string[]) => {
  const mentions = `${paths.map((path) => `@${path}`).join(" ")} `;
  chat.pendingInput = !chat.draft || /\s$/.test(chat.draft) ? `${chat.draft}${mentions}` : `${chat.draft} ${mentions}`;
};

export const mentionInChat = (...paths: string[]) => mentionIn(panes.focusedChat, ...paths);

export const quoteInChat = (text: string) => {
  const chat = panes.focusedChat;
  const quote = text.trim().split("\n").map((line) => (line ? `> ${line}` : ">")).join("\n");
  chat.pendingInput = chat.draft.trim() ? `${chat.draft.trimEnd()}\n\n${quote}\n\n` : `${quote}\n\n`;
};

export const atToken = (text: string, cursor: number): { start: number; typed: string } | null => {
  const found = AT_TOKEN.exec(text.slice(0, cursor));
  return found ? { start: cursor - found[1].length - 1, typed: found[1] } : null;
};

export const agentQuery = (typed: string) => typed.toLowerCase().replace(AGENT_PREFIX, "");

export const agentMention = (name: string) => (PLAIN_NAME.test(name) ? `@agent-${name} ` : `@"${name} (agent)" `);
