<script lang="ts">
  import type { ChatMessage, Role } from "$lib/data/chatModels";
  import AgentIcon from "$lib/screens/agents/AgentIcon.svelte";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import { toolIcon } from "$lib/ui/toolIcons";
  import { WAITING_TURN, type Running } from "../activityLook";
  import { currentStep, runningIn, runSummary, startedRows, type ToolRun } from "../toolRuns";
  import Collapsible from "./Collapsible.svelte";
  import { groupStatusOf } from "./headTones";
  import { liveCalls } from "./liveCalls";
  import NestedRows from "./NestedRows.svelte";
  import ProgramBlock from "./ProgramBlock.svelte";
  import { provideRowExpansion, rowExpansion } from "./rowExpansion";
  import { timingsShown } from "./timings";

  interface Props {
    run: ToolRun;
    running: Running;
    active: boolean;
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
      toggle: (id, unset) => {
        onRowToggle();
        rows.toggle(id, unset);
      },
    });
  }

  const timings = timingsShown();
  const calls = liveCalls();
  const live = $derived.by(() => {
    const { calls: now, backgroundIds } = calls();
    const started = startedRows(run.rows, now, backgroundIds);
    return started.length || !active ? started : run.rows.filter((row) => runningIn([row], now, backgroundIds) !== WAITING_TURN);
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
    const { calls: now, backgroundIds } = calls();
    const last = run.rows.at(-1);
    const current = run.calls.findLast((call) => runningIn([call], now, backgroundIds) === true) ?? last;
    return {
      ...run.calls[0],
      text: last?.role === "program" ? (current?.text ?? "") : "",
      children: run.calls.length > 1 || steps.some((row) => row.role !== "program") ? steps : [],
      durationMs: timed ? run.rows.reduce((total, row) => total + spent(row), 0) : null,
    };
  });
</script>

{#snippet agentLogo(glyph: string)}
  <AgentIcon url={null} class={glyph} />
{/snippet}

{#if script}
  <ProgramBlock message={script} described {status} {running} {active} {expanded} {onToggle} {onSharedLink} {onSharedMenu} />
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
    <NestedRows rows={run.rows} {active} {labelMode} {onSharedLink} {onSharedMenu} />
  </Collapsible>
{/if}
