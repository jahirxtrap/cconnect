<script lang="ts">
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
        actionLabel={offer.action?.label}
        onAction={() => floatNotice.act()}
        onDismiss={() => floatNotice.dismiss()}
      />
    {/key}
  </FloatDock>
{/if}
