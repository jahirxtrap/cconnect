<script lang="ts">
  import { untrack } from "svelte";
  import { contextSyntax } from "$lib/design/syntaxScope";
  import { VISIBLE_LINES, highlightSlices, resolveLang } from "$lib/markdown/highlighter";
  import CodeLines from "./CodeLines.svelte";
  import { DIFF_LINE } from "./diffTones";
  import { nearView } from "./nearView";
  import { viewportScrollbar } from "./scrollbar";

  interface Props {
    text: string;
    first?: number;
    lang?: string | null;
    added?: number[];
    removed?: Record<number, string[]>;
    current?: number[];
    anchor?: number | null;
    numbers?: boolean;
    class?: string;
  }

  const {
    text,
    first = 1,
    lang = null,
    added = [],
    removed = {},
    current = [],
    anchor = null,
    numbers = true,
    class: className = "",
  }: Props = $props();

  const STRETCH_LINES = 200;

  const filled = (line: string) => line.replace(/\r$/, "") || " ";

  const language = $derived(resolveLang(lang));
  const marked = $derived(new Set(added));
  const marking = $derived(new Set(current));

  let scroller = $state<HTMLDivElement | null>(null);
  let painted = $state.raw<string[][]>([]);
  let paintedSource: string | null = null;
  let paintedTheme: string | null = null;
  let sought: number | null = null;
  let reached = 0;
  let resume: (() => void) | null = null;

  const source = $derived(text.replace(/\r\n?/g, "\n"));

  const lines = $derived(source.split("\n").map(filled));

  const last = $derived(first + lines.length - 1);

  const stretches = $derived(
    Array.from({ length: Math.ceil(lines.length / STRETCH_LINES) }, (_, index) =>
      lines.slice(index * STRETCH_LINES, (index + 1) * STRETCH_LINES),
    ),
  );

  const gone = $derived(
    Object.fromEntries(Object.entries(removed).map(([number, texts]) => [number, texts.map(filled)])) as Record<number, string[]>,
  );

  const trailing = $derived(
    Object.entries(gone)
      .filter(([number]) => Number(number) > last)
      .flatMap(([, texts]) => texts),
  );

  const gutter = $derived(`calc(${String(last).length}ch + 1rem)`);

  const reach = (stretch: number) => {
    reached = Math.max(reached, stretch);
    resume?.();
  };

  const forget = () => {
    painted = [];
    paintedSource = null;
  };

  const paint = (at: number, html: string[]) => {
    const next = painted.slice();
    for (let from = 0; from < html.length; ) {
      const stretch = Math.floor((at + from) / STRETCH_LINES);
      const start = (at + from) % STRETCH_LINES;
      const taken = html.slice(from, from + STRETCH_LINES - start);
      const held = [...(next[stretch] ?? [])];
      taken.forEach((line, offset) => (held[start + offset] = line));
      next[stretch] = held;
      from += taken.length;
    }
    painted = next;
  };

  const syntaxOf = contextSyntax();

  $effect(() => {
    const body = source;
    const target = language;
    const syntax = syntaxOf();
    if (paintedSource !== body || !target) forget();
    if (!target) return;
    const slices = highlightSlices(body, target, syntax, untrack(() => (anchor === null ? 0 : anchor - first + 1)) + VISIBLE_LINES);
    let active = true;
    void (async () => {
      let at = 0;
      try {
        for await (const slice of slices) {
          if (!active) return;
          if (at === 0 && (paintedSource !== body || paintedTheme !== syntax)) {
            painted = [];
            paintedSource = body;
            paintedTheme = syntax;
          }
          paint(at, slice.map(filled));
          at += slice.length;
          while (active && at >= (reached + 1) * STRETCH_LINES) await new Promise<void>((resolve) => (resume = resolve));
          if (!active) return;
        }
      } catch {
        if (active) forget();
      }
    })();
    return () => {
      active = false;
      resume?.();
      void slices.return(undefined);
    };
  });

  $effect(() => {
    const line = anchor;
    void lines.length;
    if (line === null) {
      sought = null;
      return;
    }
    if (line === sought || !scroller) return;
    const target = scroller.querySelector(`[data-line="${line}"]`);
    if (!target) return;
    sought = line;
    target.scrollIntoView({ block: "center", behavior: "instant" });
  });
</script>

<div
  bind:this={scroller}
  {@attach viewportScrollbar}
  style="--gutter-raw: {gutter}"
  class="code-gutter {numbers ? 'code-numbers' : ''} overflow-y-auto font-mono text-body-sm leading-[18px] {className}"
>
  <div class="relative min-h-full py-3">
    {#each stretches as stretch, index (index)}
      <div {@attach nearView(() => reach(index))}>
        <CodeLines
          lines={stretch}
          painted={painted[index]}
          first={first + index * STRETCH_LINES}
          added={marked}
          current={marking}
          removed={gone}
          {anchor}
        />
      </div>
    {/each}
    {#each trailing as line, at (at)}
      <div class="code-line {DIFF_LINE.del}">{line}</div>
    {/each}
  </div>
</div>
