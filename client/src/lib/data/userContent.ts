import { plainLines, webLinks } from "$lib/markdown/render";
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

export type UserRun =
  | { kind: "text"; text: string }
  | { kind: "file"; text: string; file: UserAttachment }
  | { kind: "link"; text: string; url: string };

export interface UserContent {
  body: string;
  draft: string;
  runs: UserRun[];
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

const shownToken = (token: string): string => {
  const path = mentionedPath(token);
  return path ? fileNameOf(path) : token;
};

const attachedPaths = (line: string): string[] | null => {
  const tokens = [...line.matchAll(TOKEN_RE)];
  const paths = tokens.flatMap((token) => mentionedPath(token[0]) ?? []);
  return tokens.length && paths.length === tokens.length ? paths : null;
};

const withoutAttached = (text: string): { paths: string[]; text: string } => {
  const paths: string[] = [];
  const lines = text.split("\n").filter((line) => {
    const attached = attachedPaths(line);
    if (attached) paths.push(...attached);
    return !attached;
  });
  return { paths, text: lines.join("\n") };
};

export interface UserParts {
  body: string;
  draft: string;
  paths: string[];
  elements: PickedElement[];
  reply: ReplyMark | null;
}

export const userParts = (message: Pick<ChatMessage, "text" | "attachments">): UserParts => {
  const replied = splitReply(message.text);
  const split = splitElements(unwrapPastes(replied.text));
  const attached = withoutAttached(split.text);
  const paths: string[] = [];
  for (const path of [...(message.attachments ?? []), ...attached.paths]) {
    if (!paths.some((other) => other.endsWith(path) || path.endsWith(other))) paths.push(path);
  }
  const draft = attached.text.replace(IMAGE_MARKER_RE, "").trim();
  return { body: draft.replace(TOKEN_RE, shownToken), draft, paths, elements: split.elements, reply: replied.reply };
};

const linkRuns = (text: string): UserRun[] => {
  const runs: UserRun[] = [];
  let at = 0;
  for (const link of webLinks(text)) {
    if (link.index > at) runs.push({ kind: "text", text: text.slice(at, link.index) });
    runs.push({ kind: "link", text: link.text, url: link.url });
    at = link.lastIndex;
  }
  if (at < text.length) runs.push({ kind: "text", text: text.slice(at) });
  return runs;
};

const runsOf = (text: string, profile: Profile): UserRun[] => {
  const runs: UserRun[] = [];
  let at = 0;
  for (const token of text.matchAll(TOKEN_RE)) {
    const path = mentionedPath(token[0]);
    if (path === null) continue;
    runs.push(...linkRuns(text.slice(at, token.index)));
    const name = fileNameOf(path);
    runs.push({ kind: "file", text: name, file: { path, url: downloadUrl(path, profile), name } });
    at = token.index + token[0].length;
  }
  runs.push(...linkRuns(text.slice(at)));
  return runs;
};

export const runLines = (runs: UserRun[]): UserRun[][] => {
  const lines: UserRun[][] = [[]];
  for (const run of runs) {
    if (run.kind !== "text") {
      lines[lines.length - 1].push(run);
      continue;
    }
    run.text.split("\n").forEach((text, index) => {
      if (index) lines.push([]);
      if (text) lines[lines.length - 1].push({ kind: "text", text });
    });
  }
  return lines;
};

export const userContent = (
  message: Pick<ChatMessage, "text" | "attachments" | "images">,
  profile: Profile,
): UserContent => {
  const media: UserAttachment[] = [];
  const files: UserAttachment[] = [];
  const parts = userParts(message);
  const images = message.attachments ? [] : (message.images ?? []);
  let imageIndex = 0;

  for (const path of parts.paths) {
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
    body: parts.body,
    draft: parts.draft,
    runs: runsOf(parts.draft, profile),
    attachments: [...media, ...files],
    elements: parts.elements,
    reply: parts.reply,
  };
};

const CUT_ELEMENT = "<browser-element ";

const promptBody = (text: string) =>
  withoutAttached(readableText(text).split(CUT_ELEMENT)[0])
    .text.split("\n")
    .join(" ")
    .replace(IMAGE_MARKER_RE, "")
    .replace(TOKEN_RE, shownToken)
    .trim();

export const replyText = (reply: ReplyMark, excerpt: ReplyExcerpt): string =>
  reply.part ?? (excerpt.role === "user" ? promptBody(excerpt.text) : plainLines(excerpt.text).join(" "));
