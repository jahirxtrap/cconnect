<script lang="ts">
  import type { Snippet } from "svelte";
  import { OUTLINE_CLASS } from "./Button.svelte";
  import type { IconSource } from "./icons";
  import { menuPointOf, type MenuPoint } from "./menuSurface";
  import { middleEllipsis } from "./ellipsis";

  interface Props {
    name: string;
    url?: string;
    file?: boolean;
    icon?: IconSource;
    onclick?: () => void;
    onmenu?: ((at: MenuPoint | null) => void) | null;
    trailing?: Snippet;
  }

  const { name, url, file = false, icon: IconComponent, onclick, onmenu = null, trailing }: Props = $props();

  const contextMenu = (event: MouseEvent) => {
    if (!onmenu) return;
    event.preventDefault();
    onmenu(menuPointOf(event));
  };

  const BASE_CLASS = `relative flex max-w-60 shrink-0 items-center gap-1.5 rounded-full ${OUTLINE_CLASS} px-2.5 py-(--chat-pad-sm) select-none`;
  const pressClass = $derived(onclick ? "cursor-pointer transition-colors hover:bg-hover" : "cursor-default");
</script>

{#snippet body()}
  {#if IconComponent}
    <IconComponent size={14} class="shrink-0 text-accent" />
  {/if}
  {#if file}
    <span {@attach middleEllipsis(name)} class="min-w-0 flex-1 truncate text-left text-body-sm"></span>
  {:else}
    <span class="min-w-0 flex-1 truncate text-left text-body-sm">{name}</span>
  {/if}
{/snippet}

{#if (onclick || onmenu) && trailing}
  <div class={BASE_CLASS}>
    <button
      type="button"
      data-opens
      aria-label={name}
      onclick={() => onclick?.()}
      oncontextmenu={contextMenu}
      class="absolute inset-0 rounded-full {pressClass}"
    ></button>
    {@render body()}
    <span class="relative flex">{@render trailing()}</span>
  </div>
{:else if onclick || onmenu}
  <button type="button" data-opens data-shared={url} onclick={() => onclick?.()} oncontextmenu={contextMenu} class="{BASE_CLASS} {pressClass}">
    {@render body()}
  </button>
{:else}
  <div class={BASE_CLASS}>
    {@render body()}
    {@render trailing?.()}
  </div>
{/if}
