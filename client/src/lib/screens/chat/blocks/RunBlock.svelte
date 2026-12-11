<script lang="ts">
  import type { ChatMessage, Role } from "$lib/data/chatModels";
  import AgentIcon from "$lib/screens/agents/AgentIcon.svelte";
  import { toolIcon } from "$lib/ui/toolIcons";
  import { runSummary, type ToolRun } from "../toolRuns";
  import Collapsible from "./Collapsible.svelte";
  import NestedRows from "./NestedRows.svelte";
  import ProgramBlock from "./ProgramBlock.svelte";

  interface Props {
    run: ToolRun;
    running: boolean;
    expanded: boolean;
    onToggle: () => void;
    labelMode: (role: Role) => boolean;
    onSharedLink?: (url: string, filename: string) => void;
  }

  const { run, running, expanded, onToggle, labelMode, onSharedLink }: Props = $props();

  const failed = $derived(run.calls.some((call) => call.toolFailed));

  const script = $derived.by((): ChatMessage | null => {
    if (run.kind !== "scripts") return null;
    const timed = run.calls.every((call) => call.toolMs !== null);
    return {
      ...run.calls[0],
      children: run.rows.flatMap((row) => (row.role === "program" ? row.children : [row])),
      toolMs: timed ? run.calls.reduce((total, call) => total + (call.toolMs ?? 0), 0) : null,
    };
  });
</script>

{#snippet agentLogo(glyph: string)}
  <AgentIcon url={null} class={glyph} />
{/snippet}

{#if script}
  <ProgramBlock message={script} {running} {expanded} {onToggle} {onSharedLink} />
{:else}
  <Collapsible
    label=""
    preview={runSummary(run)}
    icon={run.kind === "agents" ? undefined : toolIcon("Script", false)}
    leading={run.kind === "agents" ? agentLogo : undefined}
    status={failed ? "failed" : null}
    {running}
    {expanded}
    {onToggle}
  >
    <NestedRows rows={run.rows} {running} {labelMode} {onSharedLink} />
  </Collapsible>
{/if}
