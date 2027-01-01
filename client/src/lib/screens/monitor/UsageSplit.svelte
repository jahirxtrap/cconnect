<script lang="ts">
  import { SEPARATOR } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import StatusDot from "$lib/ui/StatusDot.svelte";
  import { CARD_CLASS } from "./cardGrid";
  import { METRICS, type Metric } from "./metrics";

  interface Props {
    metric: Metric;
    value: string;
    own: number;
    rest: number;
    ownName: string;
    ownValue: string;
    restValue: string;
  }

  const { metric, value, own, rest, ownName, ownValue, restValue }: Props = $props();

  const PERCENT = 100;
  const OWN_CLASS = "bg-accent";
  const REST_CLASS = "bg-faint";

  const MetricIcon = $derived(METRICS[metric].icon);
  const clamp = (fraction: number) => Math.min(1, Math.max(0, fraction));
  const ownWidth = $derived(clamp(own) * PERCENT);
  const restWidth = $derived(Math.min(clamp(rest) * PERCENT, PERCENT - ownWidth));
  const filled = $derived(ownWidth + restWidth);
  const ownShare = $derived(filled ? (ownWidth / filled) * PERCENT : 0);
</script>

{#snippet share(name: string, amount: string, dotClass: string)}
  <span class="flex min-w-0 items-center gap-1.5">
    <StatusDot class={dotClass} />
    <span class="flex min-w-0 tabular-nums">
      <span class="truncate">{name}</span>
      <span class="shrink-0 whitespace-pre">{SEPARATOR}{amount}</span>
    </span>
  </span>
{/snippet}

<div class="min-w-0 {CARD_CLASS}">
  <div class="flex items-center gap-2">
    <MetricIcon size={16} class="shrink-0 text-on-surface-variant" />
    <p class="min-w-0 flex-1 truncate text-item-title">{METRICS[metric].title()}</p>
    <p class="shrink-0 text-body-md tabular-nums">{value}</p>
  </div>
  <div class="mt-2 h-1 w-full overflow-hidden rounded-full bg-outline-variant">
    <div class="flex h-full overflow-hidden rounded-full transition-[width]" style="width: {filled}%">
      <span class="block h-full shrink-0 transition-[width] {OWN_CLASS}" style="width: {ownShare}%"></span>
      <span class="block h-full min-w-0 flex-1 {REST_CLASS}"></span>
    </div>
  </div>
  <div class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-body-sm text-on-surface-variant">
    {@render share(ownName, ownValue, OWN_CLASS)}
    {@render share(t("PROCESSES_REST"), restValue, REST_CLASS)}
  </div>
</div>
