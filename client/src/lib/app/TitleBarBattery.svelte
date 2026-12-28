<script lang="ts">
  import Activity from "@lucide/svelte/icons/activity";
  import { batteryPercent, batteryState, batteryTone } from "$lib/data/battery";
  import { chatListFor } from "$lib/data/chatList.svelte";
  import { settings } from "$lib/data/settings.svelte";
  import type { LimitTone } from "$lib/data/usageWindows";
  import { t } from "$lib/i18n/index.svelte";
  import HeaderListMenu from "$lib/screens/chat/HeaderListMenu.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { batteryIcon } from "$lib/ui/batteryIcon";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import {
    LIST_ROW_ACTION_CLASS,
    LIST_ROW_CLASS,
    LIST_ROW_TRAILING_CLASS,
    MENU_ICON_SIZE,
  } from "$lib/ui/menuSurface";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { navigation } from "./navigation.svelte";

  const PERCENT = 100;
  const TONE_CLASSES: Record<LimitTone, string> = {
    accent: "text-on-surface-variant",
    orange: "text-orange",
    red: "text-red",
  };

  const list = $derived(chatListFor(backend.active));
  const power = $derived(settings.batteryIndicator ? (list?.power ?? null) : null);
</script>

{#if power}
  {const Icon = $derived(batteryIcon(power))}
  {const tone = $derived(batteryTone(power.level))}
  <HeaderListMenu
    label={backend.active?.name ?? t("BATTERY")}
    count={batteryPercent(power)}
    tip={t("BATTERY")}
    triggerClass="h-6 gap-1 px-1.5 {TONE_CLASSES[tone]}"
  >
    {#snippet trigger()}
      <Icon size={16} />
      <span class="text-body-sm tabular-nums">{batteryPercent(power)}</span>
    {/snippet}
    <div role="list" class="w-72">
      <div role="listitem" class={LIST_ROW_CLASS}>
        <Icon size={MENU_ICON_SIZE} class="shrink-0 {TONE_CLASSES[tone]}" />
        <span class="min-w-0 flex-1 truncate text-body-md">{batteryState(power)}</span>
        {#if navigation.reaches("/monitor")}
          <span class={LIST_ROW_TRAILING_CLASS}>
            <TooltipIconButton
              label={t("MONITOR")}
              class={LIST_ROW_ACTION_CLASS}
              onclick={() => navigation.navigate("/monitor")}
            >
              <Activity />
            </TooltipIconButton>
          </span>
        {/if}
      </div>
      <div class="px-2.5 pt-1 pb-1.5">
        <LinearProgress value={power.percent / PERCENT} {tone} />
      </div>
    </div>
  </HeaderListMenu>
{/if}
