<script lang="ts">
  import { formulaHtml, formulaSource, katex } from "$lib/markdown/math";
  import CopyButton from "./CopyButton.svelte";
  import { gridHeight } from "./gridHeight";
  import { HSCROLL_CLASS, hscrollbar } from "./scrollbar";

  interface Props {
    source: string;
  }

  const { source }: Props = $props();
</script>

<div {@attach gridHeight} class="group/formula relative w-full">
  <div {@attach hscrollbar({ touchIndicator: true })} class="{HSCROLL_CLASS} overflow-y-hidden px-8 text-center">
    {@html formulaHtml(katex.value, source)}
  </div>
  <CopyButton
    copy={formulaSource(source)}
    tooltip={false}
    class="absolute top-0 right-0.5 size-7 transition-opacity group-hover/formula:opacity-100 focus-visible:opacity-100 pointer-fine:opacity-0 [&_svg]:size-3.5"
  />
</div>
