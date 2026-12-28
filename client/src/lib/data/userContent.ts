import { inOneLine, webLinks } from "$lib/markdown/render";
import { fileNameOf } from "./paths";
import { hasKnownEnding, previewKindOf } from "./previewKind";
import { readableText, splitElements, type PickedElement } from "./pickedElements";
import { unwrapPastes } from "./pastedText";
import { splitReplies, type ReplyExcerpt, type ReplyMark } from "./replyTo";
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

interface SaidPart {
  reply: ReplyMark | null;
  body: string;
  draft: string;
}

export interface UserContent {
  said: (SaidPart & { runs: UserRun[] })[];
  body: string;
  draft: string;
  runs: UserRun[];
  attachments: UserAttachment[];
  elements: PickedElement[];
}

const IMAGE_MARKER_RE = /\[Image #\d+\]/g;
const SHARED_RE = /[/\\]shared[/\\](.+)$/;
const TOKEN_RE = /@"[^"]+"|\S+/g;
const QUOTED_RE = /^@"(.+)"$/;
const NEXT_MENTION_RE = /\s(?=@)/;
const FILE_END_RE = /\.\w+(?=[.,;:!?)]*(?:\s|$))/g;
const PUNCTUATION_RE = /[.,;:!?)]+$/;
const SPACE_RE = /\s/;

export const mentionToken = (path: string) => (SPACE_RE.test(path) ? `@"${path}"` : `@${path}`);

export const sharedPathIn = (path: string): string | null => SHARED_RE.exec(path)?.[1].replace(/\\/g, "/") ?? null;

const mentionedPath = (token: string): string | null =>
  token.startsWith("@") ? sharedPathIn(QUOTED_RE.exec(token)?.[1] ?? token.slice(1)) : null;

interface Token {
  text: string;
  at: number;
}

/** A mention without quotes up to the end of its file name, which may hold spaces. */
const wholeMention = (word: string, line: string): string => {
  if (QUOTED_RE.test(word) || mentionedPath(word) === null) return word;
  const own = line.split(NEXT_MENTION_RE)[0];
  const least = word.replace(PUNCTUATION_RE, "").length;
  const names = [...own.matchAll(FILE_END_RE)].map((end) => own.slice(0, end.index + end[0].length)).filter((name) => name.length >= least);
  return names.find(hasKnownEnding) ?? (names.at(-1) === own ? own : word);
};

const tokensOf = (text: string): Token[] => {
  const tokens: Token[] = [];
  const words = new RegExp(TOKEN_RE);
  for (let word = words.exec(text); word; word = words.exec(text)) {
    const token = wholeMention(word[0], text.slice(word.index).split("\n", 1)[0]);
    tokens.push({ text: token, at: word.index });
    words.lastIndex = word.index + token.length;
  }
  return tokens;
};

interface Mention {
  path: string;
  at: number;
  end: number;
}

const mentionsIn = (text: string): Mention[] =>
  tokensOf(text).flatMap((token) => {
    const path = mentionedPath(token.text);
    return path === null ? [] : [{ path, at: token.at, end: token.at + token.text.length }];
  });

const withNames = (text: string): string => {
  let shown = "";
  let from = 0;
  for (const { path, at, end } of mentionsIn(text)) {
    shown += text.slice(from, at) + fileNameOf(path);
    from = end;
  }
  return shown + text.slice(from);
};

const attachedPaths = (line: string): string[] | null => {
  const paths = mentionsIn(line).map((mention) => mention.path);
  return paths.length && paths.length === tokensOf(line).length ? paths : null;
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
  said: SaidPart[];
  body: string;
  draft: string;
  paths: string[];
  elements: PickedElement[];
}

const inLines = (texts: string[]) => texts.filter(Boolean).join("\n");

export const userParts = (message: Pick<ChatMessage, "text" | "attachments">): UserParts => {
  const parts = splitReplies(message.text).map(({ text, reply }) => {
    const { text: typed, elements } = splitElements(unwrapPastes(text));
    const attached = withoutAttached(typed);
    const draft = attached.text.replace(IMAGE_MARKER_RE, "").trim();
    return { said: { reply, draft, body: withNames(draft) }, elements, paths: attached.paths };
  });
  const paths: string[] = [];
  for (const path of [...(message.attachments ?? []), ...parts.flatMap((part) => part.paths)]) {
    if (!paths.some((other) => other.endsWith(path) || path.endsWith(other))) paths.push(path);
  }
  const said = parts.map((part) => part.said);
  return {
    said,
    body: inLines(said.map((part) => part.body)),
    draft: inLines(said.map((part) => part.draft)),
    paths,
    elements: parts.flatMap((part) => part.elements),
  };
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
  for (const mention of mentionsIn(text)) {
    const { path } = mention;
    runs.push(...linkRuns(text.slice(at, mention.at)));
    const name = fileNameOf(path);
    runs.push({ kind: "file", text: name, file: { path, url: downloadUrl(path, profile), name } });
    at = mention.end;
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
    said: parts.said.map((part) => ({ ...part, runs: runsOf(part.draft, profile) })),
    body: parts.body,
    draft: parts.draft,
    runs: runsOf(parts.draft, profile),
    attachments: [...media, ...files],
    elements: parts.elements,
  };
};

const CUT_ELEMENT = "<browser-element ";

const promptBody = (text: string) =>
  withNames(withoutAttached(readableText(text).split(CUT_ELEMENT)[0]).text)
    .split("\n")
    .join(" ")
    .replace(IMAGE_MARKER_RE, "")
    .trim();

export const replyText = (reply: ReplyMark, excerpt: ReplyExcerpt): string =>
  reply.part ?? (excerpt.role === "user" ? promptBody(excerpt.text) : inOneLine(excerpt.text));
