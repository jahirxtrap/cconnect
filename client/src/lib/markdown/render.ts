import MarkdownIt, { type Env, type Token } from "markdown-it";
import cjkFriendly from "markdown-it-cjk-friendly";
import { extensionOf } from "$lib/data/paths";
import { CCONNECT_LANG, parseCconnectBlock, type CconnectBlock } from "./cconnectBlock";
import { splitDetails } from "./details";
import { contextOf, copyContext, needed, newContext, type DocumentContext } from "./documentContext";
import { emojiRule } from "./emoji";
import { definedNotes, footnoteRules, returnLinks } from "./footnotes";
import { frontRows, splitFront, yaml, type FrontRow } from "./frontMatter";
import { githubHtml } from "./githubHtml";
import { drawFormulas, holdsFormula, katex, mathRules } from "./math";
import { proseLines } from "./proseLines";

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

export interface NoteItem {
  number: number;
  children: Segment[];
}

export type Segment =
  | { kind: "html"; html: string }
  | { kind: "code"; code: string; lang: string | null; closed: boolean }
  | { kind: "math"; source: string }
  | { kind: "images"; items: MarkdownImage[] }
  | { kind: "block"; data: CconnectBlock }
  | { kind: "details"; open: boolean; summary: string; children: Segment[] }
  | { kind: "quote"; className: string; alert: string | null; children: Segment[] }
  | { kind: "list"; ordered: boolean; items: ListItem[] }
  | { kind: "front"; source: string; rows: FrontRow[] | null }
  | { kind: "notes"; items: NoteItem[] };

const TASK_RE = /^\[([ xX])\]\s+/;
const ALERT_RE = /^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)]\s*$/i;
const SINGLE_STRIKE_RE = /^~(?![~\s])[^~\n]*[^~\s]~(?![~\p{L}\p{N}/])/u;
const STRIKE_BEFORE_RE = /[~\p{L}\p{N}/]/u;
const WEB_ADDRESS_RE = /^[\w-]+(\.[\w-]+)+(:\d+)?([/?#][^\s<>"']*[^\s<>"'.,;:!?)])?/;
const ANCHOR_DROPPED_RE = /[^\p{L}\p{N}\s_-]/gu;
const LINK_DEFINITION_RE = /^ {0,3}\[(?!\^)[^\]]+\]:\s*\S/;
const QUOTE_MARK_RE = /^[\s>]*/;
const LAST_PARAGRAPH_RE = /<\/p>\s*$/;
const DEFINITION_MARK = "]:";
const MATH_LANG = "math";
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

export const anchorName = (text: string): string =>
  text.trim().toLowerCase().replace(ANCHOR_DROPPED_RE, "").replace(/\s/g, "-");

const isTask = (token: Token) => String(token.attrGet("class") ?? "").includes("task");

const markerOf = (token: Token): string => String(token.attrGet("data-marker") ?? "");

const padOf = (token: Token): string => String(token.attrGet("data-pad") ?? "");

const engine = (html: boolean, breaks: boolean, slashedMath: boolean) => {
  const instance = new MarkdownIt({ html, linkify: true, breaks })
    .use(cjkFriendly)
    .use(mathRules, slashedMath)
    .use(footnoteRules);

  instance.linkify.add("www.", {
    validate: (text, at) => WEB_ADDRESS_RE.exec(text.slice(at))?.[0].length ?? 0,
    normalize: (match) => {
      match.url = `http://${match.url}`;
    },
  });

  instance.inline.ruler.before("strikethrough", "single_strike", (state, silent) => {
    if (state.pos > 0 && STRIKE_BEFORE_RE.test(state.src[state.pos - 1])) return false;
    const match = SINGLE_STRIKE_RE.exec(state.src.slice(state.pos, state.posMax));
    if (!match) return false;
    const end = state.pos + match[0].length;
    if (!silent) {
      const limit = state.posMax;
      state.push("s_open", "s", 1);
      state.pos++;
      state.posMax = end - 1;
      state.md.inline.tokenize(state);
      state.push("s_close", "s", -1);
      state.posMax = limit;
    }
    state.pos = end;
    return true;
  });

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

  instance.core.ruler.push("heading_anchors", (state) => {
    const anchors = contextOf(state.env)?.anchors;
    if (!anchors) return;
    state.tokens.forEach((token, index) => {
      if (token.type !== "heading_open") return;
      const name = anchorName(plainInline(state.tokens[index + 1]));
      const seen = anchors.get(name) ?? 0;
      anchors.set(name, seen + 1);
      token.attrSet("data-anchor", seen ? `${name}-${seen}` : name);
    });
  });

  instance.core.ruler.push("closed_fences", (state) => {
    let lines: string[] | null = null;
    for (const token of state.tokens) {
      if (token.type !== "fence" || !token.map) continue;
      lines ??= state.src.split("\n");
      const last = lines[token.map[1] - 1]?.replace(QUOTE_MARK_RE, "") ?? "";
      token.meta = { closed: token.map[1] - token.map[0] > 1 && last.startsWith(token.markup) };
    }
  });

  instance.use(emojiRule);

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

const md = engine(false, true, true);

const ENGINES: Record<MarkdownFlavor, InstanceType<typeof MarkdownIt>> = {
  chat: md,
  note: engine(true, true, true),
  document: engine(true, false, false),
};

const finished = (flavor: MarkdownFlavor, html: string, context: DocumentContext): string => {
  const clean = flavor === "chat" ? html : githubHtml(html);
  return holdsFormula(clean) ? drawFormulas(needed(katex, context), clean) : clean;
};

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

const PLAIN_TEXT = new Set(["text", "text_special", "code_inline", "math_inline"]);
const LINE_BREAKS = new Set(["softbreak", "hardbreak"]);
const CODE_BLOCKS = new Set(["fence", "code_block"]);
const MATH_BLOCK = "math_block";
const STANDALONE = new Set([...CODE_BLOCKS, MATH_BLOCK]);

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
    else if (STANDALONE.has(token.type) && fenceLang(token) !== CCONNECT_LANG) blocks.push(token.content);
    else if (token.type === "html_block") blocks.push(htmlText(token.content));
  }
  return blocks
    .flatMap((block) => block.split("\n"))
    .map((line) => line.replace(/\s+/g, " ").trim())
    .filter(Boolean);
};

export const inOneLine = (markdown: string): string => plainLines(markdown).join(" ");

const renderRun = (run: Token[], context: DocumentContext): string =>
  finished("chat", md.renderer.renderInline(run, md.options, context).trim(), context);

const blankInline = (child: Token): boolean =>
  LINE_BREAKS.has(child.type) || (child.type === "text" && !child.content.trim());

const inlineSegments = (token: Token, context: DocumentContext): Segment[] => {
  const children = token.children ?? [];
  if (!children.some((child) => child.type === "image")) return [];
  const result: Segment[] = [];
  let run: Token[] = [];

  const flush = () => {
    const start = run.findIndex((child) => !blankInline(child));
    const html = start < 0 ? "" : renderRun(run.slice(start, run.findLastIndex((child) => !blankInline(child)) + 1), context);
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

const listSegment = (open: Token, inner: Token[], flavor: MarkdownFlavor, context: DocumentContext): Segment => {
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
      children: fromTokens(blockTightParagraphs(inner.slice(at + 1, end), body), flavor, context, body),
    });
    at = end;
  }
  return { kind: "list", ordered: open.type === "ordered_list_open", items };
};

const standaloneSegment = (token: Token): Segment => {
  if (token.type === MATH_BLOCK) return { kind: "math", source: token.content };
  const block = fenceBlock(token);
  if (block) return { kind: "block", data: block };
  const lang = fenceLang(token);
  const closed = token.meta?.closed === true;
  return lang === MATH_LANG && closed ? { kind: "math", source: `$$\n${token.content}$$` } : { kind: "code", code: token.content, lang, closed };
};

const fromTokens = (tokens: Token[], flavor: MarkdownFlavor, context: DocumentContext, level = 0): Segment[] => {
  const result: Segment[] = [];
  const { renderer, options } = ENGINES[flavor];
  let buffer: Token[] = [];

  const flush = () => {
    if (!buffer.length) return;
    result.push({ kind: "html", html: finished(flavor, renderer.render(buffer, options, context), context) });
    buffer = [];
  };

  for (let index = 0; index < tokens.length; index++) {
    const token = tokens[index];
    if (STANDALONE.has(token.type) && token.level === level) {
      flush();
      result.push(standaloneSegment(token));
      continue;
    }
    if (LIST_OPEN.has(token.type) && token.level === level) {
      const end = closing(tokens, index);
      const inner = tokens.slice(index + 1, end);
      if (inner.some((item) => STANDALONE.has(item.type) || (flavor === "chat" && holdsImage(item)))) {
        flush();
        result.push(listSegment(token, inner, flavor, context));
        index = end;
        continue;
      }
    }
    if (token.type === "blockquote_open" && token.level === level) {
      const end = closing(tokens, index);
      const inner = tokens.slice(index + 1, end);
      if (inner.some((item) => STANDALONE.has(item.type))) {
        flush();
        result.push({
          kind: "quote",
          className: String(token.attrGet("class") ?? ""),
          alert: token.attrGet("data-alert") as string | null,
          children: fromTokens(inner, flavor, context, level + 1),
        });
        index = end;
        continue;
      }
    }
    const inline = token.type === "paragraph_open" && token.level === level ? tokens[index + 1] : undefined;
    const images = flavor === "chat" && inline?.type === "inline" ? inlineSegments(inline, context) : [];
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

const segments = (markdown: string, flavor: MarkdownFlavor, context: DocumentContext): Segment[] =>
  splitDetails(markdown).flatMap((part): Segment[] => {
    if (part.kind === "text") return fromTokens(ENGINES[flavor].parse(part.text, context), flavor, context);
    const summary = finished(flavor, ENGINES[flavor].renderInline(part.summary, context), context);
    return [{ kind: "details", open: part.open, summary, children: segments(part.body, flavor, context) }];
  });

const noteSegments = (flavor: MarkdownFlavor, context: DocumentContext): Segment[] => {
  const { numbers, uses, bodies } = context.notes;
  const items: NoteItem[] = [];
  for (const [label, number] of numbers) {
    const children = segments(bodies.get(label) ?? "", flavor, context);
    const links = returnLinks(number, uses.get(label) ?? 0);
    const last = children.at(-1);
    if (last?.kind === "html" && LAST_PARAGRAPH_RE.test(last.html)) last.html = last.html.replace(LAST_PARAGRAPH_RE, `${links}</p>`);
    else children.push({ kind: "html", html: `<p>${links}</p>` });
    items.push({ number, children });
  }
  return items.length ? [{ kind: "notes", items }] : [];
};

const CONTINUATION_RE = /^[ \t>]/;
const OPEN_ITEM_RE = /^(?:[-*+]|\d+[.)])\s/;
const DETAILS_OPEN = "<details";
const DETAILS_CLOSE = "</details>";

const occurrences = (text: string, needle: string) => text.split(needle).length - 1;

/** How much of a text is over: nothing written after it can change how that part reads. */
const settledLength = (markdown: string): number => {
  let cut = 0;
  let details = 0;
  let last = "";
  let blank = false;
  for (const { text, start } of proseLines(markdown)) {
    if (!text.trim()) {
      blank = true;
      continue;
    }
    const open = CONTINUATION_RE.test(text) || CONTINUATION_RE.test(last) || OPEN_ITEM_RE.test(last);
    if (blank && !details && !open) cut = start;
    details += occurrences(text, DETAILS_OPEN) - occurrences(text, DETAILS_CLOSE);
    last = text;
    blank = false;
  }
  return cut;
};

interface Definitions {
  links: string;
  notes: Set<string>;
}

const definitionsIn = (markdown: string): Definitions => {
  if (!markdown.includes(DEFINITION_MARK)) return { links: "", notes: new Set() };
  const lines = [...proseLines(markdown)].map(({ text }) => text);
  return { links: lines.filter((line) => LINK_DEFINITION_RE.test(line)).join("\n"), notes: definedNotes(lines) };
};

const frontSegment = (markdown: string, context: DocumentContext): { segment: Segment; length: number } | null => {
  const front = splitFront(markdown);
  if (!front) return null;
  const read = needed(yaml, context);
  const rows = read && frontRows(read, front.source);
  if (read && !rows) return null;
  return { segment: { kind: "front", source: front.source, rows }, length: markdown.length - front.rest.length };
};

export const createSegmenter = (flavor: MarkdownFlavor = "chat") => {
  let definitions = "";
  let prefix = "";
  let head: Segment[] = [];
  let context = newContext(new Set(), {});

  const startOver = (markdown: string, { links, notes }: Definitions) => {
    const env: Env = {};
    if (links) ENGINES[flavor].parse(links, env);
    context = newContext(notes, env.references);
    const front = flavor === "chat" ? null : frontSegment(markdown, context);
    head = front ? [front.segment] : [];
    prefix = markdown.slice(0, front?.length ?? 0);
  };

  return (markdown: string): Segment[] => {
    const defined = definitionsIn(markdown);
    const names = [defined.links, ...defined.notes].join("\n");
    const arrived = [...context.waiting].filter((library) => library.value !== null);
    if (!prefix || names !== definitions || arrived.length || !markdown.startsWith(prefix)) startOver(markdown, defined);
    definitions = names;
    const cut = prefix.length + settledLength(markdown.slice(prefix.length));
    if (cut > prefix.length) {
      head = [...head, ...segments(markdown.slice(prefix.length, cut), flavor, context)];
      prefix = markdown.slice(0, cut);
    }
    const last = copyContext(context);
    const pending = segments(markdown.slice(prefix.length), flavor, last);
    const notes = noteSegments(flavor, last);
    return head.length || notes.length ? merged([...head, ...pending, ...notes], false) : pending;
  };
};
