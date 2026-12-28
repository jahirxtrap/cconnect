<script lang="ts">
  import ArrowLeft from "@lucide/svelte/icons/arrow-left";
  import { navigation } from "$lib/app/navigation.svelte";
  import { holdTitleBarCover } from "$lib/app/titleBarCover.svelte";
  import type { ModPane } from "$lib/data/modModels";
  import { t } from "$lib/i18n/index.svelte";
  import { FULL_VIEW_CLASS } from "$lib/screens/chat/paneChrome";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import { OWN_SWIPE } from "$lib/ui/swipe";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import ModPaneBody from "./ModPaneBody.svelte";
  import type { ModSurface } from "./modSurface.svelte";

  interface Props {
    mods: ModSurface;
    pane: ModPane;
  }

  const { mods, pane }: Props = $props();

  let view = $state<HTMLElement | null>(null);

  const leave = () => mods.leaveFull();

  $effect(() =>
    navigation.intercept(() => {
      leave();
      return true;
    }),
  );

  $effect(() => {
    view?.querySelector<HTMLElement>("[data-mod-site]")?.focus({ preventScroll: true });
  });
</script>

<div bind:this={view} {...OWN_SWIPE} data-full-view {@attach holdTitleBarCover} class={FULL_VIEW_CLASS}>
  <AppTopBar title={pane.title} subtitle={pane.plugin}>
    {#snippet navigationIcon()}
      <TooltipIconButton label={t("BACK")} onclick={leave}>
        <ArrowLeft />
      </TooltipIconButton>
    {/snippet}
  </AppTopBar>
  <ModPaneBody {mods} {pane} full onEscape={leave} />
</div>
