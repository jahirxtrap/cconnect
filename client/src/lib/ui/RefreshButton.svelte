<script lang="ts">
  import RotateCw from "@lucide/svelte/icons/rotate-cw";
  import type { Refresh } from "$lib/data/refresh.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { isTouch } from "$lib/platform";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    refresh: Refresh;
    pullable?: boolean;
    enabled?: boolean;
    needsServer?: boolean;
  }

  const { refresh, pullable = true, enabled = true, needsServer = false }: Props = $props();
</script>

{#if !(isTouch && pullable)}
  <TooltipIconButton label={t("REFRESH")} shortcut="window.refresh" {enabled} {needsServer} onclick={() => void refresh.run()}>
    <RotateCw />
  </TooltipIconButton>
{/if}
