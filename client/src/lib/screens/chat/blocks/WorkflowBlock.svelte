<script lang="ts">
  import { formatDuration, formatTokens, joined } from "$lib/data/format";
  import { agentsByPhase, type WorkflowAgent, type WorkflowRun } from "$lib/data/workflowRun";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { inOneLine } from "$lib/markdown/render";
  import AgentIcon from "$lib/screens/agents/AgentIcon.svelte";
  import { agents } from "$lib/services/agents.svelte";
  import { contextServer } from "$lib/services/serverContext";
  import CodeBlock from "$lib/ui/CodeBlock.svelte";
  import MarkdownText from "$lib/ui/MarkdownText.svelte";
  import PlainText from "$lib/ui/PlainText.svelte";
  import { toolIcon } from "$lib/ui/toolIcons";
  import { WAITING_TURN, type Running } from "../activityLook";
  import Collapsible from "./Collapsible.svelte";
  import { groupStatusOf, type HeadStatus } from "./headTones";
  import { rowExpansion } from "./rowExpansion";

  interface Props {
    name: string;
    run: WorkflowRun;
    script: string;
    running: Running;
    rowKey: string;
    status?: HeadStatus | null;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
  }

  const {
    name,
    run,
    script,
    running,
    rowKey,
    status: ending = null,
    expanded = null,
    onToggle = null,
  }: Props = $props();

  const SCRIPT_LANG = "javascript";
  const SCRIPT_FIELD = /^script:\s*/;
  const COMPLETED = "completed";
  const FAILED = "failed";

  const server = contextServer();
  const expansion = rowExpansion();

  const phases = $derived(agentsByPhase(run));
  const ended = $derived(run.agents.filter((agent) => agent.state === "done" || agent.state === "failed"));
  const tokens = $derived(run.agents.reduce((sum, agent) => sum + (agent.tokens ?? 0), 0));

  const progressOf = (done: number, total: number) => (done < total ? `${done}/${total}` : plural("AGENTS_COUNT", total));

  const stat = $derived(
    joined(
      run.agents.length > 0 && progressOf(ended.length, run.agents.length),
      run.durationMs !== null && formatDuration(run.durationMs),
      tokens > 0 && formatTokens(tokens),
    ) || null,
  );

  const agentStatus = (agent: WorkflowAgent): HeadStatus | null => (agent.state === "failed" ? "failed" : null);

  const status = $derived.by((): HeadStatus | null => {
    if (ending || !run.status) return ending;
    if (run.status === FAILED) return "failed";
    return run.status === COMPLETED ? groupStatusOf(run.agents.map(agentStatus)) : "stopped";
  });

  const runningOf = (agent: WorkflowAgent): Running => {
    if (!running) return false;
    if (agent.state === "waiting") return WAITING_TURN;
    return agent.state === "running" && running;
  };

  const agentStat = (agent: WorkflowAgent) =>
    joined(agent.model, agent.durationMs !== null && formatDuration(agent.durationMs), !!agent.tokens && formatTokens(agent.tokens)) || null;

  const keyOf = (agent: WorkflowAgent) => `${rowKey}:${agent.index}`;
</script>

{#snippet logo(glyph: string)}
  <AgentIcon url={agents.iconOf(server(), null)} class={glyph} />
{/snippet}

<Collapsible
  label={name}
  icon={toolIcon(name, false)}
  preview={run.description ?? run.name}
  previewOpen
  {stat}
  {status}
  {running}
  {expanded}
  {onToggle}
>
  <div class="chat-gap flex flex-col">
    {#each phases as phase (phase.index)}
      {#if phase.agents.length || running}
        {#if phase.title}
          <p class="text-body-sm text-on-surface-variant">{phase.title}</p>
        {/if}
        {#each phase.agents as agent (agent.index)}
          {const key = $derived(keyOf(agent))}
          <Collapsible
            label={agent.label || t("AGENT")}
            leading={logo}
            preview={agent.state === "running" ? agent.step : inOneLine(agent.result ?? "")}
            stat={agentStat(agent)}
            status={agentStatus(agent)}
            labelOnly={!agent.prompt && !agent.result}
            running={runningOf(agent)}
            expanded={expansion ? expansion.isOpen(key) : null}
            onToggle={expansion ? () => expansion.toggle(key) : null}
          >
            <div class="chat-gap flex flex-col">
              {#if agent.prompt}
                <PlainText text={agent.prompt} class="text-on-surface-variant" />
              {/if}
              {#if agent.result}
                <MarkdownText text={agent.result} dense />
              {/if}
            </div>
          </Collapsible>
        {/each}
      {/if}
    {/each}
    {#if script.trim()}
      <CodeBlock code={script.replace(SCRIPT_FIELD, "")} lang={SCRIPT_LANG} capped />
    {/if}
  </div>
</Collapsible>
