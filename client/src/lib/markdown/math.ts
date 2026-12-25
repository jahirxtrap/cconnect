import type { MarkdownIt } from "markdown-it";
import { escapeHtml } from "$lib/data/escapeHtml";
import { FORMULA_SOURCE_CLASS } from "$lib/platform/selection";
import { LazyLibrary } from "./lazyLibrary.svelte";

type Katex = typeof import("katex").default;

const FORMULA_CLASS = "md-math";
const WIDE_CLASS = "md-math-wide";
const KEPT_FORMULAS = 500;

const BACKSLASH = "\\";
const WORD = /[\p{L}\p{N}]/u;
const BEFORE_DOLLAR = /[\p{L}\p{N}$\\]/u;
const AMOUNTS = /^[\d.,]+\s+\p{L}[\p{L}\s]*\s[\d.,]+$/u;
const DELIMITED = /^(?:\$\$([\s\S]*)\$\$|\$`([\s\S]*)`\$|\$([\s\S]*)\$|\\\(([\s\S]*)\\\)|\\\[([\s\S]*)\\\])$/;
const WIDE = /^(?:\$\$|\\\[)/;
const SPAN = new RegExp(`<span class="${FORMULA_CLASS}">([^<]*)</span>`, "g");
const ENTITIES: Record<string, string> = { "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'", "&amp;": "&" };
const ENTITY = /&(?:lt|gt|quot|#39|amp);/g;

export const katex = new LazyLibrary<Katex>(async () => {
  const [{ default: library }] = await Promise.all([import("katex"), import("katex/dist/katex.min.css")]);
  return library;
});

const unescaped = (html: string) => html.replace(ENTITY, (entity) => ENTITIES[entity]);

const drawn = new Map<string, string>();

export const formulaSource = (raw: string): string =>
  (DELIMITED.exec(raw)?.slice(1).find((part) => part !== undefined) ?? raw).trim();

/** The HTML of a formula written with its delimiters, null when it has a mistake. */
const drawFormula = (library: Katex, raw: string): string | null => {
  const kept = drawn.get(raw);
  if (kept !== undefined) return kept;
  try {
    const html = library.renderToString(formulaSource(raw), { displayMode: WIDE.test(raw), strict: false, trust: false });
    if (drawn.size >= KEPT_FORMULAS) drawn.delete(drawn.keys().next().value as string);
    drawn.set(raw, html);
    return html;
  } catch {
    return null;
  }
};

export const formulaHtml = (library: Katex | null, raw: string): string => {
  const html = library && drawFormula(library, raw);
  if (!html) return `<span class="${FORMULA_CLASS}">${escapeHtml(raw)}</span>`;
  const wide = WIDE.test(raw) ? ` ${WIDE_CLASS}` : "";
  return `<span class="${FORMULA_CLASS}${wide}"><span class="${FORMULA_SOURCE_CLASS}">${escapeHtml(raw)}</span>${html}</span>`;
};

export const holdsFormula = (html: string): boolean => html.includes(`<span class="${FORMULA_CLASS}">`);

export const drawFormulas = (library: Katex | null, html: string): string =>
  library ? html.replace(SPAN, (_span, raw: string) => formulaHtml(library, unescaped(raw))) : html;

const dollarEnd = (source: string, start: number, limit: number): number => {
  for (let at = start; at < limit; at++) {
    if (source[at] === "\n") return -1;
    if (source[at] === BACKSLASH) at++;
    else if (source[at] === "$") return at;
  }
  return -1;
};

const enclosed = (source: string, start: number, limit: number, open: string, close: string): number => {
  if (!source.startsWith(open, start)) return -1;
  const end = source.indexOf(close, start + open.length);
  return end > start + open.length && end + close.length <= limit && source.slice(start + open.length, end).trim() ? end + close.length : -1;
};

const dollarFormula = (source: string, start: number, limit: number): number => {
  if (start > 0 && BEFORE_DOLLAR.test(source[start - 1])) return -1;
  if (source.startsWith("$$", start)) return enclosed(source, start, limit, "$$", "$$");
  if (source.startsWith("$`", start)) return enclosed(source, start, limit, "$`", "`$");
  const end = dollarEnd(source, start + 1, limit);
  const inside = source.slice(start + 1, end);
  const closes = end > start + 1 && !/^\s|\s$/.test(inside) && !WORD.test(source[end + 1] ?? "");
  return closes && !AMOUNTS.test(inside) ? end + 1 : -1;
};

const BLOCKS = [
  ["$$", "$$"],
  ["\\[", "\\]"],
];

/** Formulas between dollars, and between `\(` and `\[` where the writer may be a model. */
export const mathRules = (md: MarkdownIt, slashes: boolean) => {
  const blocks = slashes ? BLOCKS : BLOCKS.slice(0, 1);

  md.inline.ruler.before("escape", "math_inline", (state, silent) => {
    const { src, pos, posMax } = state;
    const end =
      src[pos] === "$"
        ? dollarFormula(src, pos, posMax)
        : slashes && src[pos] === BACKSLASH
          ? Math.max(enclosed(src, pos, posMax, "\\(", "\\)"), enclosed(src, pos, posMax, "\\[", "\\]"))
          : -1;
    if (end < 0) return false;
    if (!silent) state.push("math_inline", "math", 0).content = src.slice(pos, end);
    state.pos = end;
    return true;
  });

  md.block.ruler.before(
    "fence",
    "math_block",
    (state, startLine, endLine, silent) => {
      if (state.sCount[startLine] - state.blkIndent >= 4) return false;
      const lineAt = (line: number) => state.src.slice(state.bMarks[line] + state.tShift[line], state.eMarks[line]).trimEnd();
      const first = lineAt(startLine);
      const [open, close] = blocks.find(([mark]) => first.startsWith(mark)) ?? [];
      if (!open || !close) return false;
      let last = startLine;
      while (!(lineAt(last).endsWith(close) && (last > startLine || first.length > open.length + close.length))) {
        last++;
        if (last >= endLine || state.isEmpty(last) || state.sCount[last] < state.blkIndent) return false;
      }
      const raw = state.getLines(startLine, last + 1, state.blkIndent, false).trim();
      const inside = raw.slice(open.length, -close.length);
      if (!inside.trim() || inside.includes(open)) return false;
      if (silent) return true;
      const token = state.push("math_block", "math", 0);
      token.content = raw;
      token.map = [startLine, last + 1];
      state.line = last + 1;
      return true;
    },
    { alt: ["paragraph", "reference", "blockquote", "list"] },
  );

  md.renderer.rules.math_inline = (tokens, index) => formulaHtml(null, tokens[index].content);
};
