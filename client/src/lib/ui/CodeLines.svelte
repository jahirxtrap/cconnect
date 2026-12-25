<script lang="ts">
  import { escapeHtml } from "$lib/data/escapeHtml";
  import { DIFF_LINE } from "./diffTones";

  interface Props {
    lines: string[];
    painted: string[] | undefined;
    first: number;
    added: ReadonlySet<number>;
    current: ReadonlySet<number>;
    removed: Record<number, string[]>;
    anchor: number | null;
  }

  const { lines, painted, first, added, current, removed, anchor }: Props = $props();

  const LINE_PX = 20;

  const row = (body: string, tone: string, here: boolean, number: number | null) =>
    `<div${number === null ? "" : ` data-line="${number}"`} class="code-line${here ? " border-accent" : ""}${tone ? ` ${tone}` : ""}">${body}</div>`;

  const html = $derived(
    lines
      .map((line, offset) => {
        const number = first + offset;
        const gone = (removed[number] ?? []).map((text) => row(escapeHtml(text), DIFF_LINE.del, number === anchor, null));
        return `${gone.join("")}${row(painted?.[offset] ?? escapeHtml(line), added.has(number) ? DIFF_LINE.add : "", current.has(number), number)}`;
      })
      .join(""),
  );
</script>

<div style="contain-intrinsic-size: auto {lines.length * LINE_PX}px" class="[content-visibility:auto]">{@html html}</div>
