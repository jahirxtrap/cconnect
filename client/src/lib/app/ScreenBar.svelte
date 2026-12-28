<script lang="ts">
  import Settings from "@lucide/svelte/icons/settings";
  import { t } from "$lib/i18n/index.svelte";
  import { companion, COMPANION_ICON } from "$lib/platform/companion.svelte";
  import { hscrollbar, SCROLL_ROW_CLASS } from "$lib/ui/scrollbar";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { navigation } from "./navigation.svelte";
  import ScreenButton from "./ScreenButton.svelte";
  import { NAV_SCREENS } from "./screens";

  interface Props {
    vertical?: boolean;
  }

  const { vertical = false }: Props = $props();
</script>

{#snippet screens()}
  {#each NAV_SCREENS as screen (screen.kind)}
    <ScreenButton
      label={t(screen.screenLabel ?? screen.label)}
      icon={screen.screenIcon ?? screen.icon}
      route={screen.route}
      onclick={screen.open}
    />
  {/each}
{/snippet}

{#if vertical}
  <div class="flex shrink-0 flex-col items-center gap-0.5">{@render screens()}</div>
{:else}
  <div {@attach hscrollbar({ wheel: true })} class="{SCROLL_ROW_CLASS} flex min-w-0 flex-1 items-center gap-0.5">
    {@render screens()}
  </div>
{/if}
<div class="flex shrink-0 items-center gap-0.5 {vertical ? 'mt-0.5 flex-col' : 'ml-1'}">
  {#if companion.supported}
    <TooltipIconButton
      label={t("COMPANION")}
      active={companion.shown}
      aria-pressed={companion.shown}
      onclick={() => void companion.toggle()}
    >
      <COMPANION_ICON />
    </TooltipIconButton>
  {/if}
  <ScreenButton label={t("SETTINGS")} icon={Settings} route="/settings" onclick={() => navigation.openSettings()} />
</div>
