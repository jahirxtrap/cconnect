import type { MarkdownIt } from "markdown-it";
import { t } from "$lib/i18n/index.svelte";
import { contextOf } from "./documentContext";

const DEFINITION = /^\[\^([^\]\s]+)\]:[ \t]*(.*)$/;
const DEFINED = /^ {0,3}\[\^([^\]\s]+)\]:/;
const REFERENCE = /^\[\^([^\]\s]+)\]/;
const BODY_INDENT = 4;

export const noteAnchor = (number: number) => `fn-${number}`;

const useAnchor = (number: number, use: number) => `fnref-${number}-${use}`;

/** The links that take a note back to each place that cites it. */
export const returnLinks = (number: number, uses: number): string =>
  Array.from(
    { length: uses },
    (_, use) => ` <a class="md-return" href="#${useAnchor(number, use + 1)}" aria-label="${t("BACK_TO_TEXT")}">↩</a>`,
  ).join("");

export const definedNotes = (lines: string[]): Set<string> => new Set(lines.flatMap((line) => DEFINED.exec(line)?.[1] ?? []));

/** Notes read apart from the text: a definition leaves it, a reference counts in the order it is met. */
export const footnoteRules = (md: MarkdownIt) => {
  md.block.ruler.before(
    "reference",
    "footnote",
    (state, startLine, endLine, silent) => {
      const context = contextOf(state.env);
      if (!context || state.sCount[startLine] - state.blkIndent >= BODY_INDENT) return false;
      const lineAt = (line: number) => state.src.slice(state.bMarks[line] + state.tShift[line], state.eMarks[line]);
      const match = DEFINITION.exec(lineAt(startLine));
      if (!match) return false;
      if (silent) return true;
      let end = startLine + 1;
      let blank = false;
      for (let line = end; line < endLine; line++) {
        if (state.isEmpty(line)) {
          blank = true;
          continue;
        }
        const indented = state.sCount[line] - state.blkIndent >= BODY_INDENT;
        if (!indented && (blank || DEFINITION.test(lineAt(line)))) break;
        end = line + 1;
      }
      const rest = state.getLines(startLine + 1, end, state.blkIndent + BODY_INDENT, false);
      context.notes.bodies.set(match[1], `${match[2]}\n${rest}`.trim());
      state.line = end;
      return true;
    },
    { alt: ["paragraph", "reference"] },
  );

  md.inline.ruler.before("link", "footnote_reference", (state, silent) => {
    const context = contextOf(state.env);
    const match = context && state.src[state.pos] === "[" ? REFERENCE.exec(state.src.slice(state.pos, state.posMax)) : null;
    if (!context || !match || !context.notes.defined.has(match[1])) return false;
    if (!silent) {
      const { numbers, uses } = context.notes;
      const label = match[1];
      if (!numbers.has(label)) numbers.set(label, numbers.size + 1);
      uses.set(label, (uses.get(label) ?? 0) + 1);
      state.push("footnote_reference", "", 0).meta = { number: numbers.get(label), use: uses.get(label) };
    }
    state.pos += match[0].length;
    return true;
  });

  md.renderer.rules.footnote_reference = (tokens, index) => {
    const { number, use } = tokens[index].meta as { number: number; use: number };
    return `<sup><a href="#${noteAnchor(number)}" data-anchor="${useAnchor(number, use)}">${number}</a></sup>`;
  };
};
