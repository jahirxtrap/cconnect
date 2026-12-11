<script lang="ts">
  import type { ChatMessage, Role } from "$lib/data/chatModels";
  import AgentIcon from "$lib/screens/agents/AgentIcon.svelte";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import { toolIcon } from "$lib/ui/toolIcons";
  import type { Running } from "../activityLook";
  import { currentStep, rowRunning, runSummary, type ToolRun } from "../toolRuns";
  import Collapsible from "./Collapsible.svelte";
  import NestedRows from "./NestedRows.svelte";
  import ProgramBlock from "./ProgramBlock.svelte";

  interface Props {
    run: ToolRun;
    running: Running;
    active: boolean;
    pendingIds: string[];
    backgroundIds: string[];
    expanded: boolean;
    onToggle: () => void;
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
    labelMode,
    onSharedLink,
    onSharedMenu = null,
  }: Props = $props();

  const runningRow = $derived(rowRunning(pendingIds, backgroundIds, active));

  const failed = $derived(run.calls.some((call) => call.toolFailed));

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
  <ProgramBlock message={script} {running} {runningRow} {expanded} {onToggle} {onSharedLink} {onSharedMenu} />
{:else}
  <Collapsible
    label=""
    preview={(active && !expanded && run.kind === "steps" && currentStep(run.rows)) || runSummary(run)}
    icon={run.kind === "agents" ? undefined : toolIcon("Script", false)}
    leading={run.kind === "agents" ? agentLogo : undefined}
    status={failed ? "failed" : null}
    {running}
    {expanded}
    {onToggle}
  >
    <NestedRows rows={run.rows} {running} {labelMode} {onSharedLink} {onSharedMenu} {runningRow} />
  </Collapsible>
{/if}
