<script lang="ts">
  import ArrowUp from "@lucide/svelte/icons/arrow-up";
  import { formatDay } from "$lib/data/time";
  import { t } from "$lib/i18n/index.svelte";
  import { PILL_BUTTON_CLASS, PILL_CLASS, PILL_GLYPH_CLASS } from "$lib/ui/chatPill";
  import LoadingIndicator from "$lib/ui/LoadingIndicator.svelte";

  interface Props {
    millis?: number | null;
    onEarlier?: (() => void) | null;
    loading?: boolean;
  }

  const { millis = null, onEarlier = null, loading = false }: Props = $props();
</script>

<div class="flex w-full justify-center gap-2 px-(--page-inset) py-(--chat-gap-sm) select-none">
  {#if millis !== null}
    <span class={PILL_CLASS}>{formatDay(millis)}</span>
  {/if}
  {#if onEarlier}
    <button type="button" disabled={loading} onclick={onEarlier} class={PILL_BUTTON_CLASS}>
      {#if loading}
        <LoadingIndicator class="{PILL_GLYPH_CLASS} text-accent" />
      {:else}
        <ArrowUp class={PILL_GLYPH_CLASS} />
      {/if}
      {t("EARLIER_MESSAGES")}
    </button>
  {/if}
</div>
