<script lang="ts">
  import Cpu from "@lucide/svelte/icons/cpu";
  import MonitorSmartphone from "@lucide/svelte/icons/monitor-smartphone";
  import Power from "@lucide/svelte/icons/power";
  import Server from "@lucide/svelte/icons/server";
  import { PANE_VIEWS, QUICK_CHAT_ICON } from "$lib/app/screens";
  import { chatListFor } from "$lib/data/chatList.svelte";
  import { KeyGate } from "$lib/data/keyGate.svelte";
  import { formatDecimal, formatSeconds, formatSize, joined } from "$lib/data/format";
  import { MILLIS_PER_SECOND } from "$lib/data/time";
  import { projectNameOf } from "$lib/data/models";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { backend, lockedProjectOf } from "$lib/services/backend.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import type { IconSource } from "$lib/ui/icons";
  import ListRow from "$lib/ui/ListRow.svelte";
  import KeyGateDialog from "$lib/ui/KeyGateDialog.svelte";
  import SettingsGroup from "$lib/ui/SettingsGroup.svelte";
  import { toolIcon } from "$lib/ui/toolIcons";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import {
    PROCESS_KINDS,
    stopProcess,
    type GpuInfo,
    type ProcessEntry,
    type ProcessesSnapshot,
    type ProcessKind,
    type ProcessPart,
    type ProcessRole,
    type ProcessUsage,
    type SystemInfo,
  } from "$lib/services/systemApi";
  import MetricGrid from "./MetricGrid.svelte";
  import { measured, METRICS, type Measured, type Metric } from "./metrics";
  import UsageSplit from "./UsageSplit.svelte";

  interface Split {
    value: string;
    own: number;
    rest: number;
    ownValue: string;
    restValue: string;
  }

  interface Props {
    snapshot: ProcessesSnapshot;
    info: SystemInfo;
    gpu: GpuInfo | null;
    width: number;
  }

  const { snapshot, info, gpu, width }: Props = $props();

  const PERCENT = 100;
  const CHILD_PADDING = "py-1.5 pl-9 pr-3";

  const VIEWS: Record<ProcessKind, string> = {
    server: "",
    chat: "chat",
    agent: "agents",
    terminal: "terminal",
    browser: "browser",
    emulator: "devices",
    other: "",
  };

  const OWN_ICONS: Partial<Record<ProcessKind, IconSource>> = { server: Server, emulator: MonitorSmartphone };

  const OTHER_ICON: IconSource = Cpu;

  const LABELS: Record<ProcessKind, string> = {
    server: "SETTINGS_SERVER",
    chat: "CHATS",
    agent: "AGENTS",
    terminal: "TERMINALS",
    browser: "BROWSER",
    emulator: "DEVICES_EMULATORS",
    other: "OTHER_PROCESSES",
  };

  const ACTIVITIES: Record<string, string> = {
    working: "WORKING",
    retrying: "WORKING",
    compacting: "COMPACTING",
    waiting: "WAITING_USER",
    persistent: "PERSISTENT_ALIVE",
  };

  const gate = new KeyGate();

  let expanded = $state<Record<number, boolean>>({});
  let stopping = $state<Record<number, boolean>>({});
  let confirming = $state<ProcessEntry | null>(null);

  const locked = $derived(lockedProjectOf(backend.active));
  const processes = $derived(locked ? snapshot.items.filter((item) => item.projectKey === locked) : snapshot.items);
  const taken = (metric: Metric) =>
    locked ? processes.reduce((sum, item) => sum + (item[metric] ?? 0), 0) : snapshot.total[metric];
  const ownName = $derived(
    locked ? projectNameOf(chatListFor(backend.active)?.projects ?? [], locked) : t("APP_NAME"),
  );

  const now = $derived.by(() => {
    void snapshot;
    return Date.now() / MILLIS_PER_SECOND;
  });

  const groups = $derived(
    PROCESS_KINDS.map((kind) => ({ kind, items: processes.filter((item) => item.kind === kind) })).filter(
      (group) => group.items.length,
    ),
  );

  const percent = (value: number) => `${formatDecimal(value, 1)}%`;

  const splitOf = (metric: Metric, busy: number, used: number, whole: number, shown: (amount: number) => string): Split => {
    const own = Math.min(taken(metric), used);
    const rest = used - own;
    return {
      value: percent(busy),
      own: whole ? own / whole : 0,
      rest: whole ? rest / whole : 0,
      ownValue: shown(own),
      restValue: shown(rest),
    };
  };

  const splits = $derived(
    measured<Split>(snapshot.graphics ? gpu : null, {
      cpu: () => splitOf("cpu", info.cpuPercent, info.cpuPercent, PERCENT, percent),
      gpu: (card) => splitOf("gpu", card.percent, card.percent, PERCENT, percent),
      memory: () => splitOf("memory", info.memoryPercent, info.memoryUsed, info.memoryTotal, formatSize),
      vram: (card) => splitOf("vram", card.memPercent, card.memUsed, card.memTotal, formatSize),
    }),
  );

  const graphicsOf = (entry: ProcessUsage) =>
    joined(
      entry.gpu !== null && `${METRICS.gpu.title()} ${percent(entry.gpu)}`,
      entry.vram !== null && `${METRICS.vram.title()} ${formatSize(entry.vram)}`,
    );

  const iconOf = (kind: ProcessKind): IconSource =>
    OWN_ICONS[kind] ?? PANE_VIEWS.find((view) => view.kind === VIEWS[kind])?.icon ?? OTHER_ICON;

  const titleOf = (item: ProcessEntry) => {
    if (item.kind === "server") return t("APP_NAME");
    if (item.kind === "chat") return item.title || t("NEW_CHAT");
    if (item.kind === "browser") return t("BROWSER");
    return item.title || item.name;
  };

  const subtitleOf = (item: ProcessEntry) =>
    joined(
      item.detail,
      item.activity && ACTIVITIES[item.activity] ? t(ACTIVITIES[item.activity]) : null,
      formatSeconds(now - item.started),
      item.processes.length > 1 ? plural("PROCESSES_COUNT", item.processes.length) : null,
    );

  const partsOf = (item: ProcessEntry): ProcessPart[] =>
    item.parts.length ? item.parts : item.processes.map((entry) => ({ ...entry, detail: null, count: 1, role: null }));

  const partTitle = (part: ProcessPart) => (part.role === "quick_chat" ? t("QUICK_CHAT") : part.name);

  const ROLE_ICONS: Record<NonNullable<ProcessRole>, IconSource> = {
    quick_chat: QUICK_CHAT_ICON,
    shell: toolIcon("Bash", false),
    mcp: toolIcon(null, true),
  };

  const partIcon = (item: ProcessEntry, part: ProcessPart): IconSource =>
    part.role ? ROLE_ICONS[part.role] : part.pid === item.pid ? iconOf(item.kind) : OTHER_ICON;

  const partSubtitle = (part: ProcessPart) =>
    joined(part.detail, part.count > 1 ? plural("PROCESSES_COUNT", part.count) : `PID ${part.pid}`);

  const expandable = (item: ProcessEntry) => partsOf(item).length > 1;

  const toggle = (pid: number) => (expanded = { ...expanded, [pid]: !expanded[pid] });

  const stop = async (item: ProcessEntry) => {
    stopping = { ...stopping, [item.pid]: true };
    const result = await gate.run((key, server) => stopProcess(item.pid, key, server));
    if (!result.ok) stopping = { ...stopping, [item.pid]: false };
  };
</script>

{#snippet split(item: Measured<Split>)}
  <UsageSplit {...item} {ownName} />
{/snippet}

{#snippet usage(entry: ProcessUsage)}
  <div class="flex shrink-0 flex-col items-end pl-3 text-right tabular-nums">
    <span class="text-body-sm">{percent(entry.cpu)}</span>
    <span class="text-caption text-on-surface-variant">{formatSize(entry.memory)}</span>
  </div>
{/snippet}

<div class="rounded-viewport min-h-0 flex-1 overflow-x-hidden overflow-y-auto px-(--page-inset) pb-(--page-inset)">
  <MetricGrid items={splits} {width} card={split} />

  {#if !processes.length}
    <EmptyState icon={OTHER_ICON} text={t("NO_PROCESSES")} class="py-10" />
  {/if}

  {#each groups as group (group.kind)}
    <SettingsGroup label={t(LABELS[group.kind])}>
      {#each group.items as item (item.pid)}
        <ListRow
          icon={iconOf(item.kind)}
          title={titleOf(item)}
          subtitle={subtitleOf(item)}
          note={graphicsOf(item)}
          onclick={expandable(item) ? () => toggle(item.pid) : undefined}
        >
          {#snippet trailing()}
            <div class="flex items-center gap-2">
              {@render usage(item)}
              {#if item.stop}
                <TooltipIconButton label={t("STOP")} enabled={!stopping[item.pid]} onclick={() => (confirming = item)}>
                  <Power />
                </TooltipIconButton>
              {/if}
            </div>
          {/snippet}
        </ListRow>
        {#if expanded[item.pid] && expandable(item)}
          {#each partsOf(item) as part (part.pid)}
            <ListRow
              icon={partIcon(item, part)}
              title={partTitle(part)}
              subtitle={partSubtitle(part)}
              note={graphicsOf(part)}
              padding={CHILD_PADDING}
            >
              {#snippet trailing()}
                {@render usage(part)}
              {/snippet}
            </ListRow>
          {/each}
        {/if}
      {/each}
    </SettingsGroup>
  {/each}
</div>

{#if confirming}
  {const target = $derived(confirming)}
  <ConfirmDialog
    title={t("STOP")}
    text={t("STOP_PROCESS_CONFIRM", titleOf(target))}
    confirmLabel={t("STOP")}
    danger
    {gate}
    onConfirm={() => {
      void stop(target);
      confirming = null;
    }}
    onDismiss={() => (confirming = null)}
  />
{/if}

<KeyGateDialog {gate} />
