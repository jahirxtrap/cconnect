<script lang="ts">
  import type { Snippet } from "svelte";
  import BackButton from "$lib/ui/BackButton.svelte";
  import { PANE_SUB_CLASS, PANE_TOP_CLASS } from "./paneChrome";
  import { paneRole, usePaneTail } from "./paneSurface";

  interface Props {
    title: string;
    actions?: Snippet;
    leading?: Snippet;
    onBack?: () => void;
  }

  const { title, actions, leading, onBack }: Props = $props();

  const centered = paneRole() === "center";
  const tailOf = usePaneTail();
  const tail = $derived(tailOf());
</script>

<div class={centered || tail ? PANE_TOP_CLASS : PANE_SUB_CLASS}>
  {#if onBack}
    <BackButton onclick={onBack} />
  {/if}
  {@render leading?.()}
  <p class="min-w-0 flex-1 truncate text-label-lg {onBack || leading ? '' : 'pl-1'}">{title}</p>
  {#if actions}
    <div class="flex shrink-0 items-center">{@render actions()}</div>
  {/if}
  {@render tail?.()}
</div>
