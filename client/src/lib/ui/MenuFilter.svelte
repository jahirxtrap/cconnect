<script lang="ts" generics="T">
  import { untrack, type Snippet } from "svelte";
  import { matchesLabel } from "$lib/data/textMatch";
  import { t } from "$lib/i18n/index.svelte";
  import { isTouch } from "$lib/platform";
  import { menuHead } from "./menuHead.svelte";
  import MenuItem from "./MenuItem.svelte";
  import SearchBar from "./SearchBar.svelte";

  interface Props {
    items: T[];
    labelOf: (item: T) => string;
    children: Snippet<[T[]]>;
  }

  const { items, labelOf, children }: Props = $props();

  const SEARCH_ABOVE = 15;
  const MENU_KEYS = new Set(["ArrowDown", "ArrowUp", "Escape", "Tab"]);

  const head = menuHead();

  let list = $state<HTMLElement | null>(null);
  let query = $state("");

  const searchable = $derived(items.length > SEARCH_ABOVE);
  const wanted = $derived(query.trim());
  const shown = $derived(wanted ? items.filter((item) => matchesLabel(labelOf(item), wanted)) : items);
  const scroller = $derived(list?.closest<HTMLElement>("[data-menu-scroller]") ?? null);

  $effect.pre(() => {
    if (searchable) return untrack(() => head.show(searchField));
  });

  $effect(() => {
    const box = scroller;
    return () => {
      box?.style.removeProperty("min-width");
      box?.style.removeProperty("flex-basis");
    };
  });

  const search = (value: string) => {
    query = value;
    if (!scroller) return;
    scroller.style.minWidth ||= `${scroller.offsetWidth}px`;
    scroller.style.flexBasis ||= `${scroller.offsetHeight}px`;
    scroller.scrollTop = 0;
  };

  const typing = (node: HTMLElement) => {
    const menu = node.closest<HTMLElement>('[role="menu"]');
    const field = node.querySelector("input");
    const previous = document.activeElement;
    if (!menu || !field) return;
    const opening = isTouch ? 0 : requestAnimationFrame(() => field.focus({ preventScroll: true }));

    const onkeydown = (event: KeyboardEvent) => {
      if (event.isComposing || event.ctrlKey || event.metaKey || event.altKey || MENU_KEYS.has(event.key)) return;
      const inField = event.target === field;
      if (!inField && (event.key.length > 1 || event.key === " ")) return;
      event.stopPropagation();
      if (!inField) {
        field.focus({ preventScroll: true });
      } else if (event.key === "Enter") {
        event.preventDefault();
        if (wanted) list?.querySelector<HTMLElement>('[role="menuitem"]:not([data-disabled])')?.click();
      }
    };

    document.addEventListener("keydown", onkeydown, true);
    return {
      destroy() {
        cancelAnimationFrame(opening);
        document.removeEventListener("keydown", onkeydown, true);
        const active = document.activeElement;
        if (previous instanceof HTMLElement && (active === document.body || menu.contains(active))) {
          previous.focus({ preventScroll: true });
        }
      },
    };
  };
</script>

{#snippet searchField()}
  <div use:typing>
    <SearchBar value={query} oninput={search} placeholder={t("SEARCH")} />
  </div>
{/snippet}

<div bind:this={list} class="contents">
  {@render children(shown)}
  {#if !shown.length && wanted}
    <MenuItem text={t("NO_RESULTS")} enabled={false} />
  {/if}
</div>
