<script lang="ts">
  import type { AgentCost } from "$lib/data/agentModels";
  import {
    formatCurrency,
    formatDuration,
    formatPercent,
    formatSize,
    formatTokens,
    formatUsage,
    usageRatio,
  } from "$lib/data/format";
  import type { PromptCache } from "$lib/data/promptCache";
  import { MILLIS_PER_MINUTE, MILLIS_PER_SECOND } from "$lib/data/time";
  import { ALERT_PERCENT, limitTone, usageWindowLabel, type LimitTone, type LimitWindow } from "$lib/data/usageWindows";
  import { t } from "$lib/i18n/index.svelte";
  import DetailTip from "$lib/ui/DetailTip.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import ProgressRing from "$lib/ui/ProgressRing.svelte";

  interface Props {
    tokens: number;
    limit: number;
    bytes: number | null;
    byteLimit: number | null;
    cache: PromptCache | null;
    limits: LimitWindow[];
    cost?: AgentCost | null;
  }

  const { tokens, limit, bytes, byteLimit, cache, limits, cost = null }: Props = $props();

  const SIZE = 20;
  const STROKE = 2.5;
  const PERCENT = 100;
  const ALERT_RATIO = ALERT_PERCENT / PERCENT;

  let shown = $state(false);
  let now = $state(Date.now());

  const cacheLeft = $derived(cache ? Math.max(0, cache.expiresAt - now) : 0);
  const cacheUnit = (left: number) => (left > MILLIS_PER_MINUTE ? MILLIS_PER_MINUTE : MILLIS_PER_SECOND);
  const untilChange = (left: number) =>
    ((left - 1) % (left > 2 * MILLIS_PER_MINUTE ? MILLIS_PER_MINUTE : MILLIS_PER_SECOND)) + 1;

  $effect(() => {
    if (!shown || !cache) return;
    const expiresAt = cache.expiresAt;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const step = () => {
      const at = Date.now();
      now = at;
      const left = expiresAt - at;
      if (left > 0) timer = setTimeout(step, untilChange(left));
    };
    step();
    return () => {
      if (timer !== null) clearTimeout(timer);
    };
  });

  const progress = $derived(usageRatio(tokens, limit));
</script>

{#snippet figure(label: string, value: string)}
  <div class="flex items-baseline justify-between gap-4">
    <span>{label}</span>
    <span class="text-on-surface-variant">{value}</span>
  </div>
{/snippet}

{#snippet meter(label: string, value: string, ratio: number, tone: LimitTone)}
  {@render figure(label, value)}
  <LinearProgress value={ratio} {tone} class="mt-1" />
{/snippet}

{#snippet gauge(label: string, used: number, cap: number, unit: (value: number) => string)}
  {const ratio = $derived(usageRatio(used, cap))}
  {@render meter(label, formatUsage(used, cap, unit), ratio, ratio >= ALERT_RATIO ? "red" : "accent")}
{/snippet}

{#snippet detail()}
  <div class="w-52">
    {@render gauge(t("CONTEXT_LABEL"), tokens, limit, formatTokens)}
    {#if bytes !== null && byteLimit !== null}
      <div class="mt-2">
        {@render gauge(t("MEDIA_LABEL"), bytes, byteLimit, formatSize)}
      </div>
    {/if}
    {#if cost}
      <div class="mt-2">
        {@render figure(t("COST_LABEL"), formatCurrency(cost.amount, cost.currency))}
      </div>
    {/if}
    {#if cache}
      {const ratio = $derived(usageRatio(cacheLeft, cache.ttl * MILLIS_PER_SECOND))}
      {const unit = $derived(cacheUnit(cacheLeft))}
      <div class="mt-2">
        {@render meter(
          t("CACHE_LABEL"),
          cacheLeft > 0 ? formatDuration(Math.ceil(cacheLeft / unit) * unit) : t("CACHE_EXPIRED"),
          ratio,
          ratio <= 1 - ALERT_RATIO ? "red" : "accent",
        )}
        <p class="mt-1 text-caption text-on-surface-variant">{t("CACHE_READ", formatPercent(cache.readRatio))}</p>
      </div>
    {/if}
    {#if limits.length}
      <div class="my-2.5 border-t border-outline-variant"></div>
      {#each limits as window, index (window.id)}
        <div class={index ? "mt-2" : ""}>
          {@render meter(
            usageWindowLabel(window.id),
            formatPercent(window.percent / PERCENT),
            window.percent / PERCENT,
            limitTone(window),
          )}
        </div>
      {/each}
    {/if}
  </div>
{/snippet}

{#snippet ring()}
  <ProgressRing
    value={progress}
    size={SIZE}
    stroke={STROKE}
    trackClass="text-outline-variant"
    class={progress >= ALERT_RATIO ? "text-red" : "text-accent"}
  />
{/snippet}

<DetailTip
  label={t("CONTEXT_USAGE")}
  bind:shown
  trigger={ring}
  class="ripple flex size-6 shrink-0 cursor-pointer items-center justify-center self-center rounded-full"
>
  {@render detail()}
</DetailTip>
