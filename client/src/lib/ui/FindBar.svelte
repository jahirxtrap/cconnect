<script module lang="ts">
  export interface FindResult {
    index: number;
    count: number;
  }
</script>

<script lang="ts">
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import ChevronUp from "@lucide/svelte/icons/chevron-up";
  import X from "@lucide/svelte/icons/x";
  import { t } from "$lib/i18n/index.svelte";
  import { keepFocus } from "./keepFocus";
  import { FLOAT_SURFACE_CLASS } from "./menuSurface";
  import SearchBar from "./SearchBar.svelte";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    query: string;
    found: FindResult | null;
    request: number;
    onQuery: (value: string) => void;
    onStep: (forward: boolean) => void;
    onClose: () => void;
    card?: HTMLDivElement | null;
    class?: string;
  }

  let { query, found, request, onQuery, onStep, onClose, card = $bindable(null), class: className = "" }: Props = $props();

  const counter = $derived(
    !query || !found ? "" : found.count && found.index < 0 ? `${found.count}` : `${found.index + 1}/${found.count}`,
  );

  const steps = $derived(found ? found.count > 0 : !!query);

  const onkeydown = (event: KeyboardEvent) => {
    if (event.key === "Enter") {
      event.preventDefault();
      onStep(!event.shiftKey);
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
</script>

<div
  bind:this={card}
  class="flex w-90 max-w-[calc(100%-1.75rem)] items-center gap-2 p-1 {FLOAT_SURFACE_CLASS} {className}"
>
  <SearchBar value={query} oninput={onQuery} placeholder={t("SEARCH")} {onkeydown} bare class="flex-1" />
  {#if counter}
    <span class="shrink-0 text-caption text-faint tabular-nums">{counter}</span>
  {/if}
  <div {@attach keepFocus} class="flex shrink-0 items-center">
    <TooltipIconButton label={t("PREVIOUS_MATCH")} enabled={steps} onclick={() => onStep(false)}>
      <ChevronUp />
    </TooltipIconButton>
    <TooltipIconButton label={t("NEXT_MATCH")} enabled={steps} onclick={() => onStep(true)}>
      <ChevronDown />
    </TooltipIconButton>
    <TooltipIconButton label={t("CLOSE")} onclick={onClose}>
      <X />
    </TooltipIconButton>
  </div>
</div>
