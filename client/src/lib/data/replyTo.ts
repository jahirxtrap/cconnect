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

export interface RepliedText {
  text: string;
  reply: ReplyMark | null;
}

export type ReplyExcerpts = Record<string, ReplyExcerpt>;

const TAG = /^<reply-to id="([\w-]+)"(?:\/>|>([\s\S]*?)<\/reply-to>)\s*/gm;
const ROLES: ReplyRole[] = ["user", "assistant", "summary"];

const escaped = (text: string) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;");
const unescaped = (text: string) => text.replace(/&lt;/g, "<").replace(/&amp;/g, "&");

const tagOf = ({ id, part }: ReplyMark) =>
  part === null ? `<reply-to id="${id}"/>` : `<reply-to id="${id}">${escaped(part)}</reply-to>`;

export const withReply = (text: string, reply: ReplyMark | null) => (reply ? `${tagOf(reply)}\n\n${text}` : text);

export const splitReplies = (text: string): RepliedText[] => {
  const tags = [...text.matchAll(TAG)];
  const opening = text.slice(0, tags[0]?.index);
  const replied = tags.map((tag, at) => ({
    text: text.slice(tag.index + tag[0].length, tags[at + 1]?.index),
    reply: { id: tag[1], part: tag[2] === undefined ? null : unescaped(tag[2]) },
  }));
  return opening || !replied.length ? [{ text: opening, reply: null }, ...replied] : replied;
};

export const repliesIn = (text: string): ReplyMark[] => splitReplies(text).flatMap(({ reply }) => reply ?? []);

export const withoutReplies = (text: string): string => text.replace(TAG, "");

export const excerptOf = (message: Pick<ChatMessage, "role" | "text" | "timestamp">): ReplyExcerpt => ({
  role: message.role === "user" ? "user" : "assistant",
  text: message.text,
  timestamp: message.timestamp,
});

const excerptFrom = (raw: unknown): ReplyExcerpt | null => {
  const fields = (raw ?? {}) as Wire;
  const role = ROLES.find((known) => known === fields.role);
  return role ? { role, text: textOf(fields, "text") ?? "", timestamp: number(fields, "ts") } : null;
};

export const excerptsFrom = (text: string, reply: unknown, joined: unknown): ReplyExcerpts => {
  const raw = [reply, ...(Array.isArray(joined) ? joined : [])];
  if (!raw.some(Boolean)) return {};
  return Object.fromEntries(
    repliesIn(text).flatMap(({ id }, at) => {
      const excerpt = excerptFrom(raw[at]);
      return excerpt ? [[id, excerpt]] : [];
    }),
  );
};

export const replyTime = (millis: number): string =>
  dayIndex(millis) === dayIndex(Date.now()) ? formatClock(millis) : formatDateShort(millis);
