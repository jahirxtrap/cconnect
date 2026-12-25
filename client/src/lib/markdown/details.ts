import { proseLines } from "./proseLines";

export type DetailsPart =
  | { kind: "text"; text: string }
  | { kind: "details"; open: boolean; summary: string; body: string };

const HAS_DETAILS = /<details\b/i;
const TAG = /<(\/?)details\b([^>]*)>/gi;
const SUMMARY = /<summary\b[^>]*>([\s\S]*?)<\/summary>/i;
const OPEN_ATTRIBUTE = /\bopen\b/i;
const DEFAULT_SUMMARY = "Details";

interface Tag {
  closes: boolean;
  open: boolean;
  start: number;
  end: number;
}

const insideCode = (line: string, index: number) => line.slice(0, index).split("`").length % 2 === 0;

const tagsOf = (markdown: string): Tag[] =>
  [...proseLines(markdown)].flatMap(({ text, start }) =>
    [...text.matchAll(TAG)]
      .filter((match) => !insideCode(text, match.index))
      .map((match) => ({
        closes: match[1] === "/",
        open: OPEN_ATTRIBUTE.test(match[2]),
        start: start + match.index,
        end: start + match.index + match[0].length,
      })),
  );

/** A text cut at its outermost closed `<details>`, whose body may hold more of them. */
export const splitDetails = (markdown: string): DetailsPart[] => {
  if (!HAS_DETAILS.test(markdown)) return [{ kind: "text", text: markdown }];
  const parts: DetailsPart[] = [];
  let from = 0;
  const opened: Tag[] = [];
  for (const tag of tagsOf(markdown)) {
    if (!tag.closes) {
      opened.push(tag);
      continue;
    }
    const first = opened.pop();
    if (!first || opened.length) continue;
    const inside = markdown.slice(first.end, tag.start);
    parts.push({ kind: "text", text: markdown.slice(from, first.start) });
    parts.push({
      kind: "details",
      open: first.open,
      summary: SUMMARY.exec(inside)?.[1]?.trim() || DEFAULT_SUMMARY,
      body: inside.replace(SUMMARY, "").trim(),
    });
    from = tag.end;
  }
  parts.push({ kind: "text", text: markdown.slice(from) });
  return parts;
};
