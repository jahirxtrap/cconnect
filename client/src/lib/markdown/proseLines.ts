const FENCE = /^[\s>]*(?:(?:[-*+]|\d+[.)])\s+)*(`{3,}|~{3,})(.*)$/;

export interface ProseLine {
  text: string;
  start: number;
}

/** The lines of a text outside its code fences. */
export function* proseLines(markdown: string): Generator<ProseLine> {
  let fence = "";
  let start = 0;
  for (const text of markdown.split("\n")) {
    const [, mark = "", info = ""] = FENCE.exec(text) ?? [];
    if (fence) {
      if (mark[0] === fence[0] && mark.length >= fence.length && !info.trim()) fence = "";
    } else if (mark && !(mark[0] === "`" && info.includes("`"))) fence = mark;
    else yield { text, start };
    start += text.length + 1;
  }
}
