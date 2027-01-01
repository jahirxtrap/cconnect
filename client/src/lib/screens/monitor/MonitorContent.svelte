<script lang="ts">
  import Binary from "@lucide/svelte/icons/binary";
  import HardDrive from "@lucide/svelte/icons/hard-drive";
  import Monitor from "@lucide/svelte/icons/monitor";
  import { batteryState, batteryTone } from "$lib/data/battery";
  import { formatDecimal, formatSeconds, formatSize, formatUnit, joined } from "$lib/data/format";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { osIcon } from "$lib/design/osIcons";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { inPane } from "$lib/screens/chat/paneSurface";
  import type { SystemInfo } from "$lib/services/systemApi";
  import { batteryIcon } from "$lib/ui/batteryIcon";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import ConnectionError from "$lib/ui/ConnectionError.svelte";
  import InfoRow from "$lib/ui/InfoRow.svelte";
  import { PREFERENCE_ROW_CLASS } from "$lib/ui/preferenceRow";
  import ServerUnavailable from "$lib/ui/ServerUnavailable.svelte";
  import MetricBar from "$lib/ui/MetricBar.svelte";
  import SettingsGroup from "$lib/ui/SettingsGroup.svelte";
  import Sparkline from "$lib/ui/Sparkline.svelte";
  import TabPager, { TAB_PAGE_CLASS } from "$lib/ui/TabPager.svelte";
  import { CARD_CLASS, evenColumns, gridOf, isNarrow } from "./cardGrid";
  import MetricGrid from "./MetricGrid.svelte";
  import { measured, METRICS, type Measured } from "./metrics";
  import { monitor } from "./monitor.svelte";
  import MonitorTabs from "./MonitorTabs.svelte";
  import NetworkPage from "./NetworkPage.svelte";
  import ProcessesPage from "./ProcessesPage.svelte";
  import ServerPage from "./ServerPage.svelte";

  interface Graph {
    detail: string;
    percent: number;
    history: number[];
  }

  interface Props {
    onLogs: () => void;
  }

  const { onLogs }: Props = $props();

  const pane = inPane();

  const BAR_COLUMNS = { wide: 3, other: 2 };
  const INSET = "px-(--page-inset) pb-(--page-inset)";
  const ICON_CLASS = "shrink-0 text-on-surface-variant";
  const ROW_INSET = "px-3";

  let width = $state(0);

  const OsIcon = $derived(osIcon(monitor.info?.osId));
  const narrow = $derived(isNarrow(width));
  const hasNetwork = $derived(monitor.network?.supported === true);

  const graphsOf = (current: SystemInfo) =>
    measured<Graph>(monitor.gpu, {
      cpu: () => ({
        detail: plural("CORES_COUNT", current.cpuCores),
        percent: current.cpuPercent,
        history: monitor.cpuHistory,
      }),
      gpu: (card) => ({
        detail: joined(card.name.replace("NVIDIA GeForce ", ""), card.temp === null ? null : formatUnit(card.temp, "celsius")),
        percent: card.percent,
        history: monitor.gpuHistory,
      }),
      memory: () => ({
        detail: `${formatSize(current.memoryUsed)} / ${formatSize(current.memoryTotal)}`,
        percent: current.memoryPercent,
        history: monitor.memHistory,
      }),
      vram: (card) => ({
        detail: `${formatSize(card.memUsed)} / ${formatSize(card.memTotal)}`,
        percent: card.memPercent,
        history: monitor.vramHistory,
      }),
    });

  const namesOf = (current: SystemInfo) =>
    measured<{ value: string }>(monitor.gpu, {
      cpu: () => ({ value: current.cpuName ?? "" }),
      gpu: (card) => ({ value: card.name }),
      memory: () => ({ value: formatSize(current.memoryTotal) }),
      vram: (card) => ({ value: formatSize(card.memTotal) }),
    }).filter((item) => item.value);

  const barCount = $derived((monitor.info?.battery ? 1 : 0) + (monitor.info?.disks.length ?? 0));
  const barColumns = $derived(narrow ? 1 : evenColumns(barCount, width, BAR_COLUMNS));
</script>

<div bind:clientWidth={width} class="flex min-h-0 flex-1 flex-col">
  {#if serverStatus.unavailable}
    <ServerUnavailable class="flex-1" />
  {:else if !monitor.info}
    <ConnectionError loading={!monitor.offline} class="flex-1" />
  {:else}
  {const current = $derived(monitor.info)}
  {#if pane}
    <div class="px-(--page-inset) pb-2">
      <MonitorTabs fill />
    </div>
  {/if}

  <TabPager selected={monitor.page} onSelect={(index) => monitor.select(index)} class="min-h-0 flex-1">
    <div class={TAB_PAGE_CLASS}>
      <div class="rounded-viewport min-h-0 flex-1 overflow-x-hidden overflow-y-auto {INSET}">
        <div class="flex flex-col gap-2.5">
          <MetricGrid items={graphsOf(current)} {width} card={graph} />

          {#if barCount}
            <div class="grid gap-2.5" style={gridOf(barColumns)}>
              {#if current.battery}
                {const battery = $derived(current.battery)}
                <MetricBar
                  icon={batteryIcon(battery)}
                  inline
                  title={t("BATTERY")}
                  subtitle={batteryState(battery)}
                  percent={battery.percent}
                  tone={batteryTone(battery.level)}
                  class={CARD_CLASS}
                />
              {/if}
              {#each current.disks as disk (disk.mount)}
                <MetricBar
                  icon={HardDrive}
                  inline
                  title={disk.mount}
                  subtitle="{formatSize(disk.used)} / {formatSize(disk.total)}"
                  percent={disk.percent}
                  class={CARD_CLASS}
                />
              {/each}
            </div>
          {/if}
        </div>

        <SettingsGroup label={t("INFORMATION")}>
          <div class="flex flex-col p-1">
            <div class={PREFERENCE_ROW_CLASS}>
              {#if OsIcon}
                <OsIcon class="size-8 shrink-0" aria-hidden="true" />
              {:else}
                <Monitor size={32} class={ICON_CLASS} />
              {/if}
              <div class="min-w-0">
                <p class="truncate text-title-md">{current.os}</p>
                <p class="truncate text-body-sm text-on-surface-variant">
                  {joined(current.hostname, formatSeconds(current.uptime))}
                </p>
              </div>
            </div>
            {#each namesOf(current) as { metric, value } (metric)}
              <InfoRow icon={METRICS[metric].icon} label={METRICS[metric].title()} {value} class={ROW_INSET} />
            {/each}
            {#if current.arch}
              <InfoRow icon={Binary} label={t("ARCHITECTURE")} value={current.arch} class={ROW_INSET} />
            {/if}
          </div>
        </SettingsGroup>
      </div>
    </div>

    <div class={TAB_PAGE_CLASS}>
      {#if monitor.processes}
        <ProcessesPage snapshot={monitor.processes} info={current} gpu={monitor.gpu} {width} />
      {:else}
        <CenteredProgress class="flex-1" />
      {/if}
    </div>

    <div class={TAB_PAGE_CLASS}>
      <ServerPage info={current} {onLogs} />
    </div>

    {#if hasNetwork && monitor.network}
      <div class={TAB_PAGE_CLASS}>
        <NetworkPage
          status={monitor.network}
          rxBytes={current.netRx}
          txBytes={current.netTx}
          onReload={() => monitor.reloadNetwork()}
        />
      </div>
    {/if}
  </TabPager>
  {/if}
</div>

{#snippet graph(item: Measured<Graph>)}
  {const metric = $derived(METRICS[item.metric])}
  <div class="min-w-0 {CARD_CLASS}">
    <div class="flex min-w-0 {narrow ? 'flex-col' : 'items-center gap-2'}">
      <div class="flex shrink-0 items-center gap-2">
        <metric.icon size={16} class={ICON_CLASS} />
        <p class="text-item-title">{metric.title()}</p>
      </div>
      <p class="min-w-0 truncate text-body-sm text-on-surface-variant {narrow ? '' : 'flex-1 text-right'}">{item.detail}</p>
    </div>
    <p class="mt-2 text-metric">
      {formatDecimal(item.percent, 0)}<span class="ml-0.5 text-body-md text-on-surface-variant">%</span>
    </p>
    <Sparkline points={item.history} capacity={monitor.historyCap} class="mt-2 h-14 w-full" />
  </div>
{/snippet}
