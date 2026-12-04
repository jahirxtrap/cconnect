import type { ChatMessage } from "./chatModels";
import { dayIndex, formatClock, formatDateShort } from "./time";
import { number, text as textOf, type Wire } from "./wire";

export type ReplyRole = "user" | "assistant" | "summary";

export interface ReplyExcerpt {
  role: ReplyRole;
  text: string;
  timestamp: number | null;
}

export interface ReplyMark {
  id: string;
  part: string | null;
}

export interface ReplyTarget extends ReplyMark {
  excerpt: ReplyExcerpt | null;
}

const TAG = /^<reply-to id="([\w-]+)"(?:\/>|>([\s\S]*?)<\/reply-to>)\s*/;
const ROLES: ReplyRole[] = ["user", "assistant", "summary"];

const escaped = (text: string) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;");
const unescaped = (text: string) => text.replace(/&lt;/g, "<").replace(/&amp;/g, "&");

const tagOf = ({ id, part }: ReplyMark) =>
  part === null ? `<reply-to id="${id}"/>` : `<reply-to id="${id}">${escaped(part)}</reply-to>`;

export const withReply = (text: string, reply: ReplyMark | null) => (reply ? `${tagOf(reply)}\n\n${text}` : text);

export const splitReply = (text: string): { text: string; reply: ReplyMark | null } => {
  const found = TAG.exec(text);
  if (!found) return { text, reply: null };
  return {
    text: text.slice(found[0].length),
    reply: { id: found[1], part: found[2] === undefined ? null : unescaped(found[2]) },
  };
};

export const excerptOf = (message: Pick<ChatMessage, "role" | "text" | "timestamp">): ReplyExcerpt => ({
  role: message.role === "user" ? "user" : "assistant",
  text: message.text,
  timestamp: message.timestamp,
});

export const excerptFrom = (raw: unknown): ReplyExcerpt | null => {
  const fields = (raw ?? {}) as Wire;
  const role = ROLES.find((known) => known === fields.role);
  return role ? { role, text: textOf(fields, "text") ?? "", timestamp: number(fields, "ts") } : null;
};

export const replyTime = (millis: number): string =>
  dayIndex(millis) === dayIndex(Date.now()) ? formatClock(millis) : formatDateShort(millis);
