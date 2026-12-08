<script lang="ts">
  import X from "@lucide/svelte/icons/x";
  import { transfers } from "$lib/data/transfers.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import HeaderListMenu from "$lib/screens/chat/HeaderListMenu.svelte";
  import DoneBadge from "$lib/ui/DoneBadge.svelte";
  import ProgressRing from "$lib/ui/ProgressRing.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import TransferList from "$lib/ui/TransferList.svelte";

  const running = $derived(transfers.active.length > 0);
  const tip = $derived(
    running
      ? t("TRANSFERS_ACTIVE", `${transfers.finished.length + 1}`, `${transfers.items.length}`)
      : t("TRANSFERS_DONE"),
  );
</script>

{#if transfers.items.length}
  <HeaderListMenu label={t("TRANSFERS")} count={transfers.count} {tip} compact peek={transfers.peek.shown}>
    {#snippet trigger()}
      {#if running}
        <ProgressRing value={transfers.progress} size={16} stroke={2} />
      {:else}
        <DoneBadge size={16} />
      {/if}
    {/snippet}
    {#snippet headerTrailing()}
      <TooltipIconButton
        label={t("CLOSE")}
        tooltip={false}
        class="-my-1 -mr-1.5 size-7"
        onclick={() => transfers.requestClose()}
      >
        <X />
      </TooltipIconButton>
    {/snippet}
    <div role="list" class="w-72">
      <TransferList />
    </div>
  </HeaderListMenu>
{/if}
