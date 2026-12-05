<script lang="ts">
  import { formatDecimal } from "$lib/data/format";
  import { ALERT_PERCENT, type LimitTone } from "$lib/data/usageWindows";
  import type { IconSource } from "./icons";
  import LinearProgress from "./LinearProgress.svelte";
  import { middleEllipsis } from "./middleEllipsis";

  interface Props {
    title: string;
    subtitle: string;
    percent: number;
    alert?: boolean | null;
    tone?: LimitTone | null;
    color?: string | null;
    showValue?: boolean;
    icon?: IconSource;
    inline?: boolean;
    class?: string;
  }

  const {
    title,
    subtitle,
    percent,
    alert = null,
    tone = null,
    color = null,
    showValue = true,
    icon: IconComponent,
    inline = false,
    class: className = "",
  }: Props = $props();

  const PERCENT = 100;
  const clamped = $derived(Math.min(PERCENT, Math.max(0, percent)));
  const alerting = $derived(alert ?? (tone === null && percent >= ALERT_PERCENT));
  const shownTone = $derived<LimitTone>(alerting ? "red" : (tone ?? "accent"));
  const heading = $derived(!!title || !!subtitle || showValue);
</script>

<div class="w-full {className}">
  {#if heading}
    <div class="flex items-center gap-2">
      {#if IconComponent}
        <IconComponent size={16} class="shrink-0 text-on-surface-variant" />
      {/if}
      {#if inline}
        <p use:middleEllipsis={title} class="min-w-0 overflow-hidden whitespace-nowrap text-item-title"></p>
        <p class="shrink-0 whitespace-nowrap text-body-sm text-on-surface-variant">{subtitle}</p>
      {:else}
        <div class="min-w-0 flex-1">
          {#if title}
            <p class="wrap-anywhere text-item-title">{title}</p>
            <p class="truncate text-body-sm text-on-surface-variant">{subtitle}</p>
          {/if}
        </div>
      {/if}
      {#if showValue}
        <p class="ml-auto shrink-0 pl-3 text-body-md">{formatDecimal(percent, 1)}%</p>
      {/if}
    </div>
  {/if}
  <LinearProgress
    value={clamped / PERCENT}
    tone={shownTone}
    color={shownTone === "accent" ? color : null}
    class={heading ? "mt-2" : ""}
  />
</div>
