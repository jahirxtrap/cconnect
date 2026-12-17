<script lang="ts">
  import { screenFor } from "$lib/app/screens";
  import { FULL_SEAT, type ModPane } from "$lib/data/modModels";
  import { t } from "$lib/i18n/index.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import ModSite from "./ModSite.svelte";
  import type { ModSurface } from "./modSurface.svelte";

  interface Props {
    mods: ModSurface;
    pane: ModPane;
    full?: boolean;
    onEscape: (() => void) | null;
  }

  const { mods, pane, full = false, onEscape }: Props = $props();

  const MODS_ICON = screenFor("mods").icon;
</script>

<ModSite
  {mods}
  component="Pane"
  instanceId={pane.id}
  placement={full ? FULL_SEAT : undefined}
  focused={mods.state.focusedId === pane.id}
  onFocusChange={(held) => mods.holdKeys(pane.id, held)}
  {onEscape}
  class="min-h-0 flex-1"
  bodyClass="px-4 py-3"
  scrollClass="rounded-viewport"
>
  {#snippet pending()}
    <CenteredProgress class="flex-1" />
  {/snippet}
  {#snippet blank()}
    <EmptyState icon={MODS_ICON} text={t("MOD_PANE_BLANK")} class="flex-1" />
  {/snippet}
</ModSite>
