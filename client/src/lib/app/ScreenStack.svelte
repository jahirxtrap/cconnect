<script lang="ts">
  import type { Snippet } from "svelte";
  import ScreenLayer from "./ScreenLayer.svelte";

  interface Props {
    open: boolean;
    over: Snippet;
    children: Snippet;
  }

  const { open, over, children }: Props = $props();

  let covered = $state(false);
</script>

<div class="flex h-full min-h-0 flex-col {open && covered ? 'hidden' : ''}" inert={open}>
  {@render children()}
</div>
{#if open}
  <ScreenLayer bind:covers={covered}>
    {@render over()}
  </ScreenLayer>
{/if}
