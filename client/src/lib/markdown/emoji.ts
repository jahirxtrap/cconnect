import type { MarkdownIt } from "markdown-it";
import { contextOf, needed } from "./documentContext";
import { LazyLibrary } from "./lazyLibrary.svelte";

const SHORTCODE = /(?<![\p{L}\p{N}]):([a-z0-9_+-]+):(?![\p{L}\p{N}])/gu;

const names = new LazyLibrary(async () => (await import("markdown-it-emoji/lib/data/full.mjs")).default);

export const emojiRule = (md: MarkdownIt) => {
  md.core.ruler.push("emoji", (state) => {
    const context = contextOf(state.env);
    if (!context) return;
    for (const { children } of state.tokens) {
      let address = false;
      for (const token of children ?? []) {
        if (token.type === "link_open") address = token.info === "auto";
        else if (token.type === "link_close") address = false;
        if (token.type !== "text" || address || token.content.search(SHORTCODE) < 0) continue;
        const known = needed(names, context);
        if (known) token.content = token.content.replace(SHORTCODE, (code, name: string) => known[name] ?? code);
      }
    }
  });
};
