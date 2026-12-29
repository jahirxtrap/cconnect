<script lang="ts">
  import ArrowLeftToLine from "@lucide/svelte/icons/arrow-left-to-line";
  import ArrowRightToLine from "@lucide/svelte/icons/arrow-right-to-line";
  import Maximize2 from "@lucide/svelte/icons/maximize-2";
  import Minimize2 from "@lucide/svelte/icons/minimize-2";
  import { navigation } from "$lib/app/navigation.svelte";
  import { dockViewing, expandViewer, moveViewer } from "$lib/app/openViewing";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { paneRole } from "./paneSurface";

  const role = paneRole();
</script>

{#if role}
  <TooltipIconButton label={t("VIEWER_MOVE")} shortcut="viewer.move" onclick={() => moveViewer(role)}>
    {#if role === "center"}
      <ArrowRightToLine />
    {:else}
      <ArrowLeftToLine />
    {/if}
  </TooltipIconButton>
  <TooltipIconButton label={t("FULL_SCREEN")} onclick={() => expandViewer(role)}>
    <Maximize2 />
  </TooltipIconButton>
{:else if navigation.dock && !layout.mobile}
  <TooltipIconButton label={t("VIEWER_DOCK")} onclick={dockViewing}>
    <Minimize2 />
  </TooltipIconButton>
{/if}
