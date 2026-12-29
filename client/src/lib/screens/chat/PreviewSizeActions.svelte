<script lang="ts">
  import Maximize2 from "@lucide/svelte/icons/maximize-2";
  import { t } from "$lib/i18n/index.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import CenterViewToggle from "./CenterViewToggle.svelte";
  import { paneRole } from "./paneSurface";

  interface Props {
    onExpand: (() => void) | null;
  }

  const { onExpand }: Props = $props();

  const centered = paneRole() === "center";
</script>

{#if centered}
  <CenterViewToggle />
{/if}
{#if onExpand}
  <TooltipIconButton label={t("EXPAND")} onclick={onExpand}>
    <Maximize2 />
  </TooltipIconButton>
{/if}
