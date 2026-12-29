<script lang="ts">
  import X from "@lucide/svelte/icons/x";
  import { transfers } from "$lib/data/transfers.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import HeaderListMenu from "$lib/screens/chat/HeaderListMenu.svelte";
  import DoneBadge from "$lib/ui/DoneBadge.svelte";
  import HeadAction from "$lib/ui/HeadAction.svelte";
  import ProgressRing from "$lib/ui/ProgressRing.svelte";
  import TransferList from "$lib/ui/TransferList.svelte";

  const running = $derived(transfers.pending.length > 0);
</script>

{#if transfers.items.length}
  <HeaderListMenu label={t("TRANSFERS")} count={transfers.count} compact peek={transfers.peek.shown}>
    {#snippet trigger()}
      {#if running}
        <ProgressRing value={transfers.progress} size={16} stroke={2} />
      {:else}
        <DoneBadge size={16} />
      {/if}
    {/snippet}
    {#snippet headerTrailing()}
      <HeadAction icon={X} label={t("CLOSE")} onclick={() => transfers.requestClose()} />
    {/snippet}
    <div role="list" class="w-72">
      <TransferList />
    </div>
  </HeaderListMenu>
{/if}
