import { plainLines } from "$lib/markdown/render";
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

const sharedPath = (mention: string): string | null => {
  const match = SHARED_RE.exec(mention.replace(/^@/, "").trim());
  return match ? match[1].replace(/\\/g, "/") : null;
};

const isMentionLine = (line: string) =>
  line.startsWith("@") && line.split(" @").every((part) => sharedPath(part) !== null);

const basename = (value: string) => value.split("/").pop() ?? value;

export const userContent = (
  message: Pick<ChatMessage, "text" | "attachments" | "images">,
  profile: Profile,
): UserContent => {
  const media: UserAttachment[] = [];
  const files: UserAttachment[] = [];
  const replied = splitReply(message.text);
  const split = splitElements(unwrapPastes(replied.text));
  let body = split.text;

  const push = (path: string, url: string) => {
    const name = basename(path);
    (previewKindOf(name) === "image" ? media : files).push({ path, url, name });
  };

  if (message.attachments) {
    for (const path of message.attachments) push(path, downloadUrl(path, profile));
    body = body
      .split("\n")
      .filter((line) => !isMentionLine(line))
      .join("\n");
  } else if (body.includes("@")) {
    const images = message.images ?? [];
    let imageIndex = 0;
    body = body
      .split("\n")
      .filter((line) => {
        if (!isMentionLine(line)) return true;
        for (const raw of line.split(" @")) {
          const path = sharedPath(raw);
          if (path === null) continue;
          const name = basename(path);
          const url = downloadUrl(path, profile);
          if (previewKindOf(name) === "image") {
            const fallback = images[imageIndex];
            imageIndex++;
            media.push({ path, url: withFallback(url, fallback), name });
          } else {
            files.push({ path, url, name });
          }
        }
        return false;
      })
      .join("\n");
  }

  return {
    body: body.replace(IMAGE_MARKER_RE, "").trim(),
    attachments: [...media, ...files],
    elements: split.elements,
    reply: replied.reply,
  };
};

const CUT_ELEMENT = "<browser-element ";

const promptBody = (text: string) =>
  readableText(text)
    .split(CUT_ELEMENT)[0]
    .split("\n")
    .filter((line) => !isMentionLine(line))
    .join(" ")
    .replace(IMAGE_MARKER_RE, "")
    .trim();

export const replyText = (reply: ReplyMark, excerpt: ReplyExcerpt): string =>
  reply.part ?? (excerpt.role === "user" ? promptBody(excerpt.text) : plainLines(excerpt.text).join(" "));
