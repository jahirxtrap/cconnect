<script lang="ts" generics="T = null">
  import type { Snippet } from "svelte";
  import type { MenuPoint } from "./menuSurface";
  import PopupMenu from "./PopupMenu.svelte";

  interface Props {
    label?: string;
    side?: "top" | "bottom";
    align?: "start" | "center" | "end";
    children: Snippet<[T]>;
  }

  const { label, side, align, children }: Props = $props();

  let shown = $state.raw<{ anchor: MenuPoint | HTMLElement; item: T } | null>(null);

  export const show = (anchor: MenuPoint | HTMLElement, item: T) => {
    shown = { anchor, item };
  };
</script>

{#if shown}
  <PopupMenu open onOpenChange={(open) => !open && (shown = null)} anchor={shown.anchor} {label} {side} {align}>
    {@render children(shown.item)}
  </PopupMenu>
{/if}
