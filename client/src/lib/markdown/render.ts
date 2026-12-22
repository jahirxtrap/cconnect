import MarkdownIt from "markdown-it";
import cjkFriendly from "markdown-it-cjk-friendly";
import { extensionOf } from "$lib/data/previewKind";
import { CCONNECT_LANG, parseCconnectBlock, type CconnectBlock } from "./cconnectBlock";
import { githubHtml } from "./githubHtml";

type Token = ReturnType<InstanceType<typeof MarkdownIt>["parse"]>[number];

export interface MarkdownImage {
  url: string;
  alt: string;
}

export interface ListItem {
  marker: string;
  pad: string;
  className: string;
  children: Segment[];
}

export type Segment =
  | { kind: "html"; html: string }
  | { kind: "code"; code: string; lang: string | null }
  | { kind: "images"; items: MarkdownImage[] }
  | { kind: "block"; data: CconnectBlock }
  | { kind: "details"; summary: string; children: Segment[] }
  | { kind: "quote"; className: string; alert: string | null; children: Segment[] }
  | { kind: "list"; ordered: boolean; items: ListItem[] };

const DETAILS_RE = /<details\b[^>]*>([\s\S]*?)<\/details>/i;
const SUMMARY_RE = /<summary\b[^>]*>([\s\S]*?)<\/summary>/i;
const TASK_RE = /^\[([ xX])\]\s+/;
const ALERT_RE = /^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)]\s*$/i;
const DEFAULT_SUMMARY = "Details";
const ITEM_LOOKAHEAD = 3;
const ALERT_LOOKAHEAD = 2;

const BULLETS = ["•", "◦", "▪"];
const LIST_OPEN = new Set(["bullet_list_open", "ordered_list_open"]);
const LIST_CLOSE = new Set(["bullet_list_close", "ordered_list_close"]);
const PARAGRAPH = new Set(["paragraph_open", "paragraph_close"]);

const BACKSLASH = 0x5c;
const WINDOWS_PATH_RE = /^[("'[]*(?:[A-Za-z]:\\|\\\\[^\\\s]|\.{1,2}\\)/;
const TOKEN_HEAD_RE = /\S*$/;
const TOKEN_TAIL_RE = /^\S*/;
const CELL_BREAK_RE = /<br\s*\/?>/i;
const CELL_OPEN = new Set(["td_open", "th_open"]);
const CELL_CLOSE = new Set(["td_close", "th_close"]);

const MARKER_PAD = "0";

const digits = (value: number) => String(value).length;

const isTask = (token: Token) => String(token.attrGet("class") ?? "").includes("task");

const markerOf = (token: Token): string => String(token.attrGet("data-marker") ?? "");

const padOf = (token: Token): string => String(token.attrGet("data-pad") ?? "");

const engine = (html: boolean, breaks: boolean) => {
  const instance = new MarkdownIt({ html, linkify: true, breaks }).use(cjkFriendly);

  instance.inline.ruler.before("escape", "windows_path", (state, silent) => {
    if (state.src.charCodeAt(state.pos) !== BACKSLASH) return false;
    const head = TOKEN_HEAD_RE.exec(state.src.slice(0, state.pos))?.[0] ?? "";
    const tail = TOKEN_TAIL_RE.exec(state.src.slice(state.pos))?.[0] ?? "";
    if (!WINDOWS_PATH_RE.test(head + tail)) return false;
    if (!silent) state.pending += "\\";
    state.pos++;
    return true;
  });

  instance.core.ruler.push("cell_breaks", (state) => {
    let inCell = false;
    for (const token of state.tokens) {
      if (CELL_OPEN.has(token.type)) inCell = true;
      else if (CELL_CLOSE.has(token.type)) inCell = false;
      else if (inCell && token.type === "inline" && token.children) {
        token.children = token.children.flatMap((child) =>
          child.type !== "text"
            ? [child]
            : child.content.split(CELL_BREAK_RE).flatMap((part, index) => {
                const text = Object.assign(new state.Token("text", "", 0), { content: part });
                return index === 0 ? [text] : [new state.Token("hardbreak", "br", 0), text];
              }),
        );
      }
    }
    return true;
  });

  instance.core.ruler.push("task_markers", (state) => {
    const tokens = state.tokens;
    tokens.forEach((token, index) => {
      if (token.type !== "list_item_open") return;
      const inline = tokens.slice(index + 1, index + 1 + ITEM_LOOKAHEAD).find((item) => item.type === "inline");
      const match = inline?.content.match(TASK_RE);
      if (!inline || !match) return;
      inline.content = inline.content.replace(TASK_RE, "");
      const first = inline.children?.[0];
      if (first) first.content = first.content.replace(TASK_RE, "");
      token.attrJoin("class", match[1].toLowerCase() === "x" ? "task task-done" : "task");
    });
    return true;
  });

  instance.core.ruler.push("list_markers", (state) => {
    const lists: { ordered: boolean; next: number; widest: number }[] = [];
    let bullets = 0;
    state.tokens.forEach((token, index) => {
      if (token.type === "ordered_list_open") {
        const start = Number(token.attrGet("start") ?? 1);
        const items = state.tokens
          .slice(index + 1, closing(state.tokens, index))
          .filter((item) => item.type === "list_item_open" && item.level === token.level + 1 && !isTask(item)).length;
        lists.push({ ordered: true, next: start, widest: digits(start + Math.max(items, 1) - 1) });
      } else if (token.type === "bullet_list_open") {
        lists.push({ ordered: false, next: 0, widest: 0 });
        bullets++;
      } else if (LIST_CLOSE.has(token.type)) {
        if (lists.pop()?.ordered === false) bullets--;
      } else if (token.type === "list_item_open") {
        const list = lists[lists.length - 1];
        const task = isTask(token);
        const number = list?.ordered && !task ? list.next++ : null;
        const marker = String(token.attrGet("class") ?? "").includes("task-done")
          ? "☑"
          : task
            ? "☐"
            : number !== null
              ? `${number}.`
              : BULLETS[Math.min(Math.max(bullets, 1) - 1, BULLETS.length - 1)];
        const pad = number !== null && list ? MARKER_PAD.repeat(list.widest - digits(number)) : "";
        token.attrSet("data-marker", marker);
        if (pad) token.attrSet("data-pad", pad);
      }
    });
    return true;
  });

  instance.core.ruler.push("github_alerts", (state) => {
    const tokens = state.tokens;
    tokens.forEach((token, index) => {
      if (token.type !== "blockquote_open") return;
      const inline = tokens.slice(index + 1, index + 1 + ALERT_LOOKAHEAD).find((item) => item.type === "inline");
      const match = inline?.content.split("\n")[0].match(ALERT_RE);
      if (!inline || !match) return;
      const kind = match[1].toLowerCase();
      token.attrJoin("class", `md-alert md-alert-${kind}`);
      token.attrSet("data-alert", kind);
      inline.content = inline.content.split("\n").slice(1).join("\n");
      inline.children = inline.children?.slice(inline.children.findIndex((child) => child.type === "softbreak") + 1) ?? [];
    });
    return true;
  });

  instance.renderer.rules.list_item_open = (tokens, index, options, _env, self) => {
    const pad = padOf(tokens[index]);
    const padding = pad ? ` data-pad="${pad}"` : "";
    return `${self.renderToken(tokens, index, options)}<div class="li-body"><span class="li-marker"${padding}>${markerOf(tokens[index])}&nbsp;</span>`;
  };

  instance.renderer.rules.list_item_close = (tokens, index, options, _env, self) =>
    `</div>${self.renderToken(tokens, index, options)}`;

  return instance;
};

export type MarkdownFlavor = "chat" | "note" | "document";

const md = engine(false, true);

const ENGINES: Record<MarkdownFlavor, InstanceType<typeof MarkdownIt>> = {
  chat: md,
  note: engine(true, true),
  document: engine(true, false),
};

const cleaned = (flavor: MarkdownFlavor, html: string): string => (flavor === "chat" ? html : githubHtml(html));

export const renderInline = (markdown: string): string => md.renderInline(markdown);

export const webLinks = (text: string) => md.linkify.match(text) ?? [];

const WIKI_LINK_RE = /\[\[([^\]|\n]+)(?:\|([^\]\n]+))?\]\]/g;

const WIKI_NOTE = ".md";

const wikiTarget = (target: string): string => {
  const [path, ...anchor] = target.split("#");
  return `${extensionOf(path) ? path : `${path}${WIKI_NOTE}`}${anchor.map((part) => `#${part}`).join("")}`;
};

export const wikiLinks = (markdown: string): string =>
  markdown.replace(
    WIKI_LINK_RE,
    (_match, target: string, label?: string) => `[${(label ?? target).trim()}](${wikiTarget(target.trim())})`,
  );

const spokenInline = (token: Token): string => {
  let href: string | null = null;
  let text = "";
  for (const child of token.children ?? []) {
    if (child.type === "link_open") href = String(child.attrGet("href") ?? "");
    else if (child.type === "link_close") href = null;
    else if ((child.type === "text" || child.type === "code_inline") && child.content !== href) text += child.content;
    else if (child.type === "softbreak" || child.type === "hardbreak") text += " ";
  }
  return text.replace(/\s+/g, " ").trim();
};

export const speakableParagraphs = (markdown: string): string[] => {
  const paragraphs: string[] = [];
  let row: string[] | null = null;
  for (const token of md.parse(markdown, {})) {
    if (token.type === "tr_open") row = [];
    else if (token.type === "tr_close" && row) {
      if (row.length) paragraphs.push(row.join(", "));
      row = null;
    } else if (token.type === "inline") {
      const text = spokenInline(token);
      if (text) (row ?? paragraphs).push(text);
    }
  }
  return paragraphs;
};

const BLANK_RUN_RE = /\n{3,}/g;

const fenceLang = (token: Token): string | null => token.info.trim().split(/\s+/)[0] || null;

const fenceBlock = (token: Token): CconnectBlock | null =>
  token.type === "fence" && fenceLang(token) === CCONNECT_LANG ? parseCconnectBlock(token.content) : null;

export const withoutBlocks = (markdown: string): string => {
  const dropped = new Set<number>();
  for (const token of md.parse(markdown, {})) {
    if (!token.map || !fenceBlock(token)) continue;
    for (let line = token.map[0]; line < token.map[1]; line++) dropped.add(line);
  }
  if (!dropped.size) return markdown;
  return markdown
    .split("\n")
    .filter((_line, index) => !dropped.has(index))
    .join("\n")
    .replace(BLANK_RUN_RE, "\n\n")
    .trim();
};

const PLAIN_TEXT = new Set(["text", "text_special", "code_inline"]);
const LINE_BREAKS = new Set(["softbreak", "hardbreak"]);
const CODE_BLOCKS = new Set(["fence", "code_block"]);

const plainInline = (token: Token): string =>
  (token.children ?? [])
    .map((child) => (PLAIN_TEXT.has(child.type) ? child.content : LINE_BREAKS.has(child.type) ? "\n" : ""))
    .join("");

const htmlText = (html: string): string =>
  new DOMParser().parseFromString(githubHtml(html), "text/html").body.textContent ?? "";

export const plainLines = (markdown: string): string[] => {
  const blocks: string[] = [];
  let row: string[] | null = null;
  for (const token of ENGINES.note.parse(markdown, {})) {
    if (token.type === "tr_open") row = [];
    else if (token.type === "tr_close" && row) {
      blocks.push(row.join(", "));
      row = null;
    } else if (token.type === "inline") (row ?? blocks).push(plainInline(token));
    else if (CODE_BLOCKS.has(token.type) && fenceLang(token) !== CCONNECT_LANG) blocks.push(token.content);
    else if (token.type === "html_block") blocks.push(htmlText(token.content));
  }
  return blocks
    .flatMap((block) => block.split("\n"))
    .map((line) => line.replace(/\s+/g, " ").trim())
    .filter(Boolean);
};

const renderRun = (run: Token[]): string => md.renderer.renderInline(run, md.options, {}).trim();

const blankInline = (child: Token): boolean =>
  LINE_BREAKS.has(child.type) || (child.type === "text" && !child.content.trim());

const inlineSegments = (token: Token): Segment[] => {
  const children = token.children ?? [];
  if (!children.some((child) => child.type === "image")) return [];
  const result: Segment[] = [];
  let run: Token[] = [];

  const flush = () => {
    const start = run.findIndex((child) => !blankInline(child));
    const html = start < 0 ? "" : renderRun(run.slice(start, run.findLastIndex((child) => !blankInline(child)) + 1));
    if (html) result.push({ kind: "html", html: `<p>${html}</p>` });
    run = [];
  };

  for (const child of children) {
    const url = child.type === "image" ? child.attrGet("src") : null;
    if (!url) {
      run.push(child);
      continue;
    }
    flush();
    result.push({ kind: "images", items: [{ url: String(url), alt: child.content }] });
  }
  flush();
  return result;
};

const holdsImage = (token: Token): boolean =>
  token.type === "inline" && (token.children ?? []).some((child) => child.type === "image");

const merged = (list: Segment[], joinHtml = true): Segment[] =>
  list.reduce<Segment[]>((acc, segment) => {
    const last = acc[acc.length - 1];
    if (segment.kind === "images" && last?.kind === "images") last.items.push(...segment.items);
    else if (joinHtml && segment.kind === "html" && last?.kind === "html") last.html += segment.html;
    else acc.push(segment.kind === "images" ? { ...segment, items: [...segment.items] } : { ...segment });
    return acc;
  }, []);

const closing = (tokens: Token[], index: number): number => {
  const { type, level } = tokens[index];
  const close = type.replace(/_open$/, "_close");
  for (let at = index + 1; at < tokens.length; at++) if (tokens[at].type === close && tokens[at].level === level) return at;
  return tokens.length;
};

const blockTightParagraphs = (tokens: Token[], level: number): Token[] => {
  for (const token of tokens) {
    if (!PARAGRAPH.has(token.type) || token.level !== level || !token.hidden) continue;
    token.hidden = false;
    token.tag = "div";
  }
  return tokens;
};

const listSegment = (open: Token, inner: Token[], flavor: MarkdownFlavor): Segment => {
  const items: ListItem[] = [];
  for (let at = 0; at < inner.length; at++) {
    const token = inner[at];
    if (token.type !== "list_item_open" || token.level !== open.level + 1) continue;
    const end = closing(inner, at);
    const body = token.level + 1;
    items.push({
      marker: markerOf(token),
      pad: padOf(token),
      className: String(token.attrGet("class") ?? ""),
      children: fromTokens(blockTightParagraphs(inner.slice(at + 1, end), body), flavor, body),
    });
    at = end;
  }
  return { kind: "list", ordered: open.type === "ordered_list_open", items };
};

const fromTokens = (tokens: Token[], flavor: MarkdownFlavor, level = 0): Segment[] => {
  const result: Segment[] = [];
  const renderer = ENGINES[flavor];
  let buffer: Token[] = [];

  const flush = () => {
    if (!buffer.length) return;
    result.push({ kind: "html", html: cleaned(flavor, renderer.renderer.render(buffer, renderer.options, {})) });
    buffer = [];
  };

  for (let index = 0; index < tokens.length; index++) {
    const token = tokens[index];
    if (CODE_BLOCKS.has(token.type) && token.level === level) {
      flush();
      const block = fenceBlock(token);
      result.push(block ? { kind: "block", data: block } : { kind: "code", code: token.content, lang: fenceLang(token) });
      continue;
    }
    if (LIST_OPEN.has(token.type) && token.level === level) {
      const end = closing(tokens, index);
      const inner = tokens.slice(index + 1, end);
      if (inner.some((item) => CODE_BLOCKS.has(item.type) || (flavor === "chat" && holdsImage(item)))) {
        flush();
        result.push(listSegment(token, inner, flavor));
        index = end;
        continue;
      }
    }
    if (token.type === "blockquote_open" && token.level === level) {
      const end = closing(tokens, index);
      const inner = tokens.slice(index + 1, end);
      if (inner.some((item) => CODE_BLOCKS.has(item.type))) {
        flush();
        result.push({
          kind: "quote",
          className: String(token.attrGet("class") ?? ""),
          alert: token.attrGet("data-alert") as string | null,
          children: fromTokens(inner, flavor, level + 1),
        });
        index = end;
        continue;
      }
    }
    const inline = token.type === "paragraph_open" && token.level === level ? tokens[index + 1] : undefined;
    const images = flavor === "chat" && inline?.type === "inline" ? inlineSegments(inline) : [];
    if (images.length) {
      flush();
      result.push(...images);
      index += 2;
      continue;
    }
    buffer.push(token);
  }
  flush();
  return merged(result);
};

export const segments = (markdown: string, flavor: MarkdownFlavor = "chat"): Segment[] => {
  const match = DETAILS_RE.exec(markdown);
  if (!match) return fromTokens(ENGINES[flavor].parse(markdown, {}), flavor);
  const body = match[1];
  const summary = cleaned(flavor, ENGINES[flavor].renderInline(SUMMARY_RE.exec(body)?.[1]?.trim() || DEFAULT_SUMMARY));
  const start = match.index;
  return [
    ...segments(markdown.slice(0, start), flavor),
    { kind: "details", summary, children: segments(body.replace(SUMMARY_RE, "").trim(), flavor) },
    ...segments(markdown.slice(start + match[0].length), flavor),
  ];
};

const BLANK_LINE_RE = /\n[ \t]*\r?\n/g;
const CONTINUATION_RE = /[ \t>]/;
const OPEN_ITEM_RE = /^\s*(?:[-*+]|\d+[.)])\s|^\s*>/;
const FENCE = "```";
const DETAILS_OPEN = "<details";
const DETAILS_CLOSE = "</details>";

const occurrences = (text: string, needle: string) => text.split(needle).length - 1;

const endsBlock = (chunk: string) => {
  const lines = chunk.split("\n").filter((line) => line.trim());
  return !OPEN_ITEM_RE.test(lines[lines.length - 1] ?? "");
};

export const createSegmenter = (flavor: MarkdownFlavor = "chat") => {
  let prefix = "";
  let head: Segment[] = [];
  let fences = 0;
  let details = 0;

  return (markdown: string): Segment[] => {
    if (!markdown.startsWith(prefix)) {
      prefix = "";
      head = [];
      fences = 0;
      details = 0;
    }
    const tail = markdown.slice(prefix.length);
    let cut = 0;
    let cutFences = fences;
    let cutDetails = details;
    let seenFences = fences;
    let seenDetails = details;
    let from = 0;
    BLANK_LINE_RE.lastIndex = 0;
    for (let match = BLANK_LINE_RE.exec(tail); match; match = BLANK_LINE_RE.exec(tail)) {
      const chunk = tail.slice(from, match.index);
      seenFences += occurrences(chunk, FENCE);
      seenDetails += occurrences(chunk, DETAILS_OPEN) - occurrences(chunk, DETAILS_CLOSE);
      from = match.index + match[0].length;
      const settled = seenFences % 2 === 0 && seenDetails === 0 && endsBlock(chunk);
      if (settled && from < tail.length && !CONTINUATION_RE.test(tail[from])) {
        cut = from;
        cutFences = seenFences;
        cutDetails = seenDetails;
      }
    }
    if (cut > 0) {
      head = [...head, ...segments(tail.slice(0, cut), flavor)];
      prefix = markdown.slice(0, prefix.length + cut);
      fences = cutFences;
      details = cutDetails;
    }
    const pending = segments(markdown.slice(prefix.length), flavor);
    return head.length ? merged([...head, ...pending], false) : pending;
  };
};
