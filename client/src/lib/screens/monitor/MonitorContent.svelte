<script lang="ts">
  import BatteryCharging from "@lucide/svelte/icons/battery-charging";
  import BatteryFull from "@lucide/svelte/icons/battery-full";
  import BatteryLow from "@lucide/svelte/icons/battery-low";
  import BatteryMedium from "@lucide/svelte/icons/battery-medium";
  import Binary from "@lucide/svelte/icons/binary";
  import Cpu from "@lucide/svelte/icons/cpu";
  import Gpu from "@lucide/svelte/icons/gpu";
  import HardDrive from "@lucide/svelte/icons/hard-drive";
  import Layers from "@lucide/svelte/icons/layers";
  import MemoryStick from "@lucide/svelte/icons/memory-stick";
  import Monitor from "@lucide/svelte/icons/monitor";
  import { formatDecimal, formatSeconds, formatSize, formatUnit, joined } from "$lib/data/format";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { osIcon } from "$lib/design/osIcons";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { inPane } from "$lib/screens/chat/paneSurface";
  import { COMPACT_WIDTH } from "$lib/platform/layout.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import ConnectionError from "$lib/ui/ConnectionError.svelte";
  import type { IconSource } from "$lib/ui/icons";
  import InfoRow from "$lib/ui/InfoRow.svelte";
  import { PREFERENCE_ROW_CLASS } from "$lib/ui/preferenceRow";
  import ServerUnavailable from "$lib/ui/ServerUnavailable.svelte";
  import MetricBar from "$lib/ui/MetricBar.svelte";
  import SettingsGroup from "$lib/ui/SettingsGroup.svelte";
  import Sparkline from "$lib/ui/Sparkline.svelte";
  import { viewportScrollbar } from "$lib/ui/scrollbar";
  import TabPager, { TAB_PAGE_CLASS } from "$lib/ui/TabPager.svelte";
  import { monitor } from "./monitor.svelte";
  import MonitorTabs from "./MonitorTabs.svelte";
  import NetworkPage from "./NetworkPage.svelte";
  import ProcessesPage from "./ProcessesPage.svelte";
  import ServerPage from "./ServerPage.svelte";

  interface Graph {
    icon: IconSource;
    title: string;
    detail: string;
    percent: number;
    history: number[];
  }

  interface Props {
    onLogs: () => void;
  }

  const { onLogs }: Props = $props();

  const pane = inPane();

  const LOW_BATTERY = 20;
  const PERCENT = 100;
  const BATTERY_LEVELS = [BatteryLow, BatteryMedium, BatteryFull];
  const WIDE_WIDTH = 880;
  const GRAPH_COLUMNS = { wide: 4, other: 3, narrow: 2 };
  const BAR_COLUMNS = { wide: 3, other: 2, narrow: 1 };
  const INSET = "px-(--page-inset) pb-(--page-inset)";
  const CARD_CLASS = "rounded-panel bg-card p-3.5";
  const ICON_CLASS = "shrink-0 text-on-surface-variant";
  const ROW_INSET = "px-3";

  let width = $state(0);

  const OsIcon = $derived(osIcon(monitor.info?.osId));
  const narrow = $derived(width < COMPACT_WIDTH);
  const wide = $derived(width >= WIDE_WIDTH);
  const hasNetwork = $derived(monitor.network?.supported === true);

  const graphs = $derived.by((): Graph[] => {
    const current = monitor.info;
    const gpu = monitor.gpu;
    if (!current) return [];
    return [
      {
        icon: Cpu,
        title: "CPU",
        detail: plural("CORES_COUNT", current.cpuCores),
        percent: current.cpuPercent,
        history: monitor.cpuHistory,
      },
      ...(gpu
        ? [
            {
              icon: Gpu,
              title: "GPU",
              detail: joined(gpu.name.replace("NVIDIA GeForce ", ""), gpu.temp === null ? null : formatUnit(gpu.temp, "celsius")),
              percent: gpu.percent,
              history: monitor.gpuHistory,
            },
          ]
        : []),
      {
        icon: MemoryStick,
        title: t("MEMORY"),
        detail: `${formatSize(current.memoryUsed)} / ${formatSize(current.memoryTotal)}`,
        percent: current.memoryPercent,
        history: monitor.memHistory,
      },
      ...(gpu
        ? [
            {
              icon: Layers,
              title: "VRAM",
              detail: `${formatSize(gpu.memUsed)} / ${formatSize(gpu.memTotal)}`,
              percent: gpu.memPercent,
              history: monitor.vramHistory,
            },
          ]
        : []),
    ];
  });

  const columnsFor = (count: number, limit: number) => {
    for (let columns = Math.min(count, limit); columns > 1; columns--) {
      if (count % columns === 0) return columns;
    }
    return 1;
  };

  const gridOf = (columns: number) => `grid-template-columns: repeat(${columns}, minmax(0, 1fr))`;

  const graphColumns = $derived(
    narrow
      ? Math.min(graphs.length, GRAPH_COLUMNS.narrow)
      : columnsFor(graphs.length, wide ? GRAPH_COLUMNS.wide : GRAPH_COLUMNS.other),
  );
  const barCount = $derived((monitor.info?.battery ? 1 : 0) + (monitor.info?.disks.length ?? 0));
  const barColumns = $derived(
    columnsFor(barCount, narrow ? BAR_COLUMNS.narrow : wide ? BAR_COLUMNS.wide : BAR_COLUMNS.other),
  );

  const batteryIcon = (percent: number, plugged: boolean) =>
    plugged
      ? BatteryCharging
      : BATTERY_LEVELS[Math.min(BATTERY_LEVELS.length - 1, Math.floor((percent / PERCENT) * BATTERY_LEVELS.length))];

</script>

<div bind:clientWidth={width} class="flex min-h-0 flex-1 flex-col">
  {#if serverStatus.unavailable}
    <ServerUnavailable class="flex-1" />
  {:else if !monitor.info}
    <ConnectionError loading={!monitor.offline} class="flex-1" />
  {:else}
  {@const current = monitor.info}
  {@const gpu = monitor.gpu}
  {#if pane}
    <div class="px-(--page-inset) pb-2">
      <MonitorTabs fill />
    </div>
  {/if}

  <TabPager selected={monitor.page} onSelect={(index) => monitor.select(index)} class="min-h-0 flex-1">
    <div class={TAB_PAGE_CLASS}>
      <div use:viewportScrollbar class="rounded-viewport min-h-0 flex-1 overflow-x-hidden overflow-y-auto {INSET}">
        <div class="flex flex-col gap-2.5">
          <div class="grid gap-2.5" style={gridOf(graphColumns)}>
            {#each graphs as item (item.title)}
              {@render graph(item)}
            {/each}
          </div>

          {#if barCount}
            <div class="grid gap-2.5" style={gridOf(barColumns)}>
              {#if current.battery}
                {@const battery = current.battery}
                <MetricBar
                  icon={batteryIcon(battery.percent, battery.plugged)}
                  inline
                  title={t("BATTERY")}
                  subtitle={battery.plugged
                    ? t("BATTERY_PLUGGED")
                    : battery.secsLeft !== null
                      ? t("BATTERY_REMAINING", formatSeconds(battery.secsLeft))
                      : t("BATTERY_ON_BATTERY")}
                  percent={battery.percent}
                  alert={battery.percent < LOW_BATTERY && !battery.plugged}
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
            {#if current.cpuName}
              <InfoRow icon={Cpu} label="CPU" value={current.cpuName} class={ROW_INSET} />
            {/if}
            {#if gpu}
              <InfoRow icon={Gpu} label="GPU" value={gpu.name} class={ROW_INSET} />
            {/if}
            <InfoRow icon={MemoryStick} label={t("MEMORY")} value={formatSize(current.memoryTotal)} class={ROW_INSET} />
            {#if gpu}
              <InfoRow icon={Layers} label="VRAM" value={formatSize(gpu.memTotal)} class={ROW_INSET} />
            {/if}
            {#if current.arch}
              <InfoRow icon={Binary} label={t("ARCHITECTURE")} value={current.arch} class={ROW_INSET} />
            {/if}
          </div>
        </SettingsGroup>
      </div>
    </div>

    <div class={TAB_PAGE_CLASS}>
      {#if monitor.processes}
        <ProcessesPage snapshot={monitor.processes} info={current} />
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

{#snippet graph(item: Graph)}
  <div class="min-w-0 {CARD_CLASS}">
    <div class="flex min-w-0 {narrow ? 'flex-col' : 'items-center gap-2'}">
      <div class="flex shrink-0 items-center gap-2">
        <item.icon size={16} class={ICON_CLASS} />
        <p class="text-item-title">{item.title}</p>
      </div>
      <p class="min-w-0 truncate text-body-sm text-on-surface-variant {narrow ? '' : 'flex-1 text-right'}">{item.detail}</p>
    </div>
    <p class="mt-2 text-metric">
      {formatDecimal(item.percent, 0)}<span class="ml-0.5 text-body-md text-on-surface-variant">%</span>
    </p>
    <Sparkline points={item.history} capacity={monitor.historyCap} class="mt-2 h-14 w-full" />
  </div>
{/snippet}
