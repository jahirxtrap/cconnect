<script lang="ts">
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import ChevronUp from "@lucide/svelte/icons/chevron-up";
  import type { SearchAddon } from "@xterm/addon-search";
  import { t } from "$lib/i18n/index.svelte";
  import { FLOAT_SURFACE_CLASS } from "$lib/ui/menuSurface";
  import SearchBar, { HEADER_SEARCH_CLASS } from "$lib/ui/SearchBar.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { searchDecorations } from "./theme";

  interface Props {
    search: SearchAddon;
    request: number;
    onClose: () => void;
  }

  const { search, request, onClose }: Props = $props();

  let card = $state<HTMLDivElement | null>(null);
  let query = $state("");
  let found = $state<{ index: number; count: number } | null>(null);

  const counter = $derived(
    !query || !found
      ? ""
      : found.count === 0
        ? t("NO_RESULTS")
        : found.index < 0
          ? `${found.count}`
          : `${found.index + 1}/${found.count}`,
  );

  const step = (forward: boolean, incremental = false) => {
    if (!query || !card) return;
    const options = { incremental, decorations: searchDecorations(card) };
    if (forward) search.findNext(query, options);
    else search.findPrevious(query, options);
  };

  const edit = (value: string) => {
    query = value;
    if (value) step(true, true);
    else {
      search.clearDecorations();
      found = null;
    }
  };

  const onkeydown = (event: KeyboardEvent) => {
    if (event.key === "Enter") {
      event.preventDefault();
      step(!event.shiftKey);
    } else if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      onClose();
    }
  };

  $effect(() => {
    void request;
    const field = card?.querySelector("input");
    field?.focus();
    field?.select();
  });

  $effect(() => {
    const results = search.onDidChangeResults(({ resultIndex, resultCount }) => {
      found = { index: resultIndex, count: resultCount };
    });
    return () => {
      results.dispose();
      search.clearDecorations();
    };
  });
</script>

<div
  bind:this={card}
  class="absolute top-3 right-3.5 z-10 flex {HEADER_SEARCH_CLASS} max-w-[calc(100%-1.75rem)] items-center gap-2 p-1 {FLOAT_SURFACE_CLASS}"
>
  <SearchBar value={query} oninput={edit} placeholder={t("SEARCH")} {onkeydown} {onClose} class="flex-1" />
  {#if counter}
    <span class="shrink-0 text-caption text-faint tabular-nums">{counter}</span>
  {/if}
  <div class="flex shrink-0 items-center">
    <TooltipIconButton label={t("PREVIOUS_MATCH")} enabled={!!found?.count} onclick={() => step(false)}>
      <ChevronUp />
    </TooltipIconButton>
    <TooltipIconButton label={t("NEXT_MATCH")} enabled={!!found?.count} onclick={() => step(true)}>
      <ChevronDown />
    </TooltipIconButton>
  </div>
</div>
