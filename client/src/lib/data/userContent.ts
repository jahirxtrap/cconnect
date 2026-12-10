import { plainLines } from "$lib/markdown/render";
import { fileNameOf } from "./paths";
import { previewKindOf } from "./previewKind";
import { readableText, splitElements, type PickedElement } from "./pickedElements";
import { unwrapPastes } from "./pastedText";
import { splitReply, type ReplyExcerpt, type ReplyMark } from "./replyTo";
import { withFallback } from "./url";
import type { Profile } from "$lib/services/backend.svelte";
import { downloadUrl } from "$lib/services/sharedApi";
import type { ChatMessage } from "./chatModels";

export interface UserAttachment {
  path: string;
  url: string;
  name: string;
}

export interface UserContent {
  body: string;
  attachments: UserAttachment[];
  elements: PickedElement[];
  reply: ReplyMark | null;
}

const IMAGE_MARKER_RE = /\[Image #\d+\]/g;
const SHARED_RE = /[/\\]shared[/\\](.+)$/;
const TOKEN_RE = /@"[^"]+"|\S+/g;
const QUOTED_RE = /^@"(.+)"$/;
const SPACE_RE = /\s/;

export const mentionToken = (path: string) => (SPACE_RE.test(path) ? `@"${path}"` : `@${path}`);

const mentionedPath = (token: string): string | null => {
  if (!token.startsWith("@")) return null;
  const match = SHARED_RE.exec(QUOTED_RE.exec(token)?.[1] ?? token.slice(1));
  return match ? match[1].replace(/\\/g, "/") : null;
};

const splitMentions = (line: string): { paths: string[]; rest: string } => {
  const tokens = [...line.matchAll(TOKEN_RE)];
  const pathOf = (index: number) => mentionedPath(tokens[index][0]);
  let first = 0;
  while (first < tokens.length && pathOf(first) !== null) first++;
  let last = tokens.length;
  while (last > first && pathOf(last - 1) !== null) last--;
  const edges = [...tokens.keys()].filter((index) => index < first || index >= last);
  const paths = edges.flatMap((index) => pathOf(index) ?? []);
  const rest = first < last ? line.slice(tokens[first].index, tokens[last - 1].index + tokens[last - 1][0].length) : "";
  return { paths, rest };
};

const withoutMentions = (text: string): { paths: string[]; text: string } => {
  const paths: string[] = [];
  const lines = text.split("\n").flatMap((line) => {
    const split = splitMentions(line);
    paths.push(...split.paths);
    return split.paths.length && !split.rest ? [] : [split.paths.length ? split.rest : line];
  });
  return { paths, text: lines.join("\n") };
};

export const userContent = (
  message: Pick<ChatMessage, "text" | "attachments" | "images">,
  profile: Profile,
): UserContent => {
  const media: UserAttachment[] = [];
  const files: UserAttachment[] = [];
  const replied = splitReply(message.text);
  const split = splitElements(unwrapPastes(replied.text));
  const mentions = withoutMentions(split.text);
  const images = message.attachments ? [] : (message.images ?? []);
  const seen: string[] = [];
  const known = (path: string) => seen.some((other) => other.endsWith(path) || path.endsWith(other));
  let imageIndex = 0;

  for (const path of [...(message.attachments ?? []), ...mentions.paths]) {
    if (known(path)) continue;
    seen.push(path);
    const name = fileNameOf(path);
    const url = downloadUrl(path, profile);
    if (previewKindOf(name) === "image") {
      media.push({ path, url: withFallback(url, images[imageIndex]), name });
      imageIndex++;
    } else {
      files.push({ path, url, name });
    }
  }

  return {
    body: mentions.text.replace(IMAGE_MARKER_RE, "").trim(),
    attachments: [...media, ...files],
    elements: split.elements,
    reply: replied.reply,
  };
};

const CUT_ELEMENT = "<browser-element ";

const promptBody = (text: string) =>
  withoutMentions(readableText(text).split(CUT_ELEMENT)[0])
    .text.split("\n")
    .join(" ")
    .replace(IMAGE_MARKER_RE, "")
    .trim();

export const replyText = (reply: ReplyMark, excerpt: ReplyExcerpt): string =>
  reply.part ?? (excerpt.role === "user" ? promptBody(excerpt.text) : plainLines(excerpt.text).join(" "));
