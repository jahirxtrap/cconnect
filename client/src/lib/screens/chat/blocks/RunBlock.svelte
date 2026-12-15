<script lang="ts">
  import type { ChatMessage, Role } from "$lib/data/chatModels";
  import AgentIcon from "$lib/screens/agents/AgentIcon.svelte";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import { toolIcon } from "$lib/ui/toolIcons";
  import type { Running } from "../activityLook";
  import { currentStep, rowRunning, runSummary, startedRows, type ToolRun } from "../toolRuns";
  import Collapsible from "./Collapsible.svelte";
  import { groupStatusOf } from "./headTones";
  import NestedRows from "./NestedRows.svelte";
  import ProgramBlock from "./ProgramBlock.svelte";
  import { provideRowExpansion, rowExpansion } from "./rowExpansion";
  import { timingsShown } from "./timings";

  interface Props {
    run: ToolRun;
    running: Running;
    active: boolean;
    pendingIds: string[];
    backgroundIds: string[];
    expanded: boolean;
    onToggle: () => void;
    onRowToggle: () => void;
    labelMode: (role: Role) => boolean;
    onSharedLink?: (url: string, filename: string) => void;
    onSharedMenu?: SharedMenuHandler | null;
  }

  const {
    run,
    running,
    active,
    pendingIds,
    backgroundIds,
    expanded,
    onToggle,
    onRowToggle,
    labelMode,
    onSharedLink,
    onSharedMenu = null,
  }: Props = $props();

  const rows = rowExpansion();
  if (rows) {
    provideRowExpansion({
      isOpen: rows.isOpen,
      toggle: (id) => {
        onRowToggle();
        rows.toggle(id);
      },
    });
  }

  const timings = timingsShown();
  const runningRow = $derived(rowRunning(pendingIds, backgroundIds, active));
  const live = $derived.by(() => {
    const started = startedRows(run.rows, pendingIds, backgroundIds);
    return started.length || !active ? started : run.rows.filter((row) => !row.waiting);
  });

  const status = $derived(groupStatusOf(run.calls.filter((call) => call.toolFailed).length, run.calls.length));

  const script = $derived.by((): ChatMessage | null => {
    if (run.kind !== "scripts") return null;
    const timed = run.calls.every((call) => call.durationMs !== null);
    const spent = (row: ChatMessage) => (row.role === "program" || row.role === "thinking" ? (row.durationMs ?? 0) : 0);
    const steps = run.rows.flatMap((row) =>
      row.role !== "program"
        ? [row]
        : [...(row.text || !row.children.length ? [{ ...row, children: [] }] : []), ...row.children],
    );
    return {
      ...run.calls[0],
      text: run.rows.at(-1)?.role === "program" ? (run.rows.at(-1)?.text ?? "") : "",
      children: steps.some((row) => row.role !== "program") ? steps : [],
      durationMs: timed ? run.rows.reduce((total, row) => total + spent(row), 0) : null,
    };
  });
</script>

{#snippet agentLogo(glyph: string)}
  <AgentIcon url={null} class={glyph} />
{/snippet}

{#if script}
  <ProgramBlock message={script} described {running} {runningRow} {expanded} {onToggle} {onSharedLink} {onSharedMenu} />
{:else}
  <Collapsible
    label=""
    preview={(!expanded && run.kind === "steps" && running && currentStep(live)) || runSummary(run, timings())}
    icon={run.kind === "agents" ? undefined : toolIcon("Script", false)}
    leading={run.kind === "agents" ? agentLogo : undefined}
    {status}
    {running}
    {expanded}
    {onToggle}
  >
    <NestedRows rows={run.rows} {running} {labelMode} {onSharedLink} {onSharedMenu} {runningRow} />
  </Collapsible>
{/if}
