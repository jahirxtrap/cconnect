<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import FloatDock from "./FloatDock.svelte";
  import { floatNotice } from "./floatNotice.svelte";
  import NoticeCard from "./NoticeCard.svelte";
</script>

{#if floatNotice.current}
  {@const offer = floatNotice.current}
  <FloatDock stacked raised>
    {#key offer.id}
      <NoticeCard
        text={offer.text}
        actionLabel={offer.undo ? t("UNDO") : null}
        onAction={() => floatNotice.undo()}
        onDismiss={() => floatNotice.dismiss()}
      />
    {/key}
  </FloatDock>
{/if}
