<script lang="ts">
  import { navigation } from "$lib/app/navigation.svelte";
  import ScreenLayer from "$lib/app/ScreenLayer.svelte";
  import type { ModPane } from "$lib/data/modModels";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import ModPaneBody from "./ModPaneBody.svelte";
  import type { ModSurface } from "./modSurface.svelte";

  interface Props {
    mods: ModSurface;
    pane: ModPane;
  }

  const { mods, pane }: Props = $props();

  let view = $state<HTMLElement | null>(null);

  const leave = () => mods.leaveFull();

  navigation.intercept(() => leave, { screen: true });

  $effect(() => {
    view?.querySelector<HTMLElement>("[data-mod-site]")?.focus({ preventScroll: true });
  });
</script>

<ScreenLayer full bind:element={view}>
  <AppTopBar title={pane.title} subtitle={pane.plugin} onBack={leave} />
  <ModPaneBody {mods} {pane} full onEscape={leave} />
</ScreenLayer>
