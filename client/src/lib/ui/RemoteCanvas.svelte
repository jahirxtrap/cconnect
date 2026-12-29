<script lang="ts">
  import type { HTMLCanvasAttributes, HTMLInputAttributes } from "svelte/elements";

  interface Props extends HTMLCanvasAttributes {
    canvas?: HTMLCanvasElement | null;
    typer?: HTMLInputElement | null;
    typing: Pick<HTMLInputAttributes, "oninput" | "onkeydown" | "onkeyup">;
  }

  let { canvas = $bindable(null), typer = $bindable(null), typing, class: className = "", ...rest }: Props = $props();
</script>

<canvas
  bind:this={canvas}
  tabindex="0"
  class="max-h-full max-w-full touch-none bg-background outline-none {className}"
  oncontextmenu={(event) => event.preventDefault()}
  {...rest}
></canvas>
<input
  bind:this={typer}
  type="text"
  tabindex="-1"
  autocomplete="off"
  autocapitalize="off"
  autocorrect="off"
  spellcheck={false}
  class="pointer-events-none absolute bottom-0 left-0 size-px opacity-0"
  {...typing}
/>
