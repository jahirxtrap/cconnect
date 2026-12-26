import { list, number, record, text, type Wire } from "./wire";

const AGENT_STATES = ["waiting", "running", "done", "failed"] as const;

export type WorkflowAgentState = (typeof AGENT_STATES)[number];

export interface WorkflowAgent {
  index: number;
  label: string;
  phase: number | null;
  state: WorkflowAgentState;
  model: string | null;
  tokens: number | null;
  durationMs: number | null;
  step: string | null;
  prompt: string | null;
  result: string | null;
}

export interface WorkflowPhase {
  index: number | null;
  title: string;
}

export interface WorkflowRun {
  name: string | null;
  description: string | null;
  status: string | null;
  durationMs: number | null;
  phases: WorkflowPhase[];
  agents: WorkflowAgent[];
}

const agentOf = (raw: Wire): WorkflowAgent => ({
  index: number(raw, "index") ?? 0,
  label: text(raw, "label") ?? "",
  phase: number(raw, "phase"),
  state: AGENT_STATES.find((state) => state === raw.state) ?? "waiting",
  model: text(raw, "model"),
  tokens: number(raw, "tokens"),
  durationMs: number(raw, "duration_ms"),
  step: text(raw, "step"),
  prompt: text(raw, "prompt"),
  result: text(raw, "result"),
});

const runOf = (raw: Wire): WorkflowRun => ({
  name: text(raw, "name"),
  description: text(raw, "description"),
  status: text(raw, "status"),
  durationMs: number(raw, "duration_ms"),
  phases: list(raw, "phases").map((phase) => ({ index: number(phase, "index"), title: text(phase, "title") ?? "" })),
  agents: list(raw, "agents").map(agentOf),
});

export const workflowRunIn = (raw: Wire, key: string): WorkflowRun | null => (raw[key] ? runOf(record(raw, key)) : null);

export const grownRun = (before: WorkflowRun | null, now: WorkflowRun): WorkflowRun => {
  const changed = new Set(now.agents.map((agent) => agent.index));
  const kept = (before?.agents ?? []).filter((agent) => !changed.has(agent.index));
  return { ...now, agents: [...kept, ...now.agents].sort((one, other) => one.index - other.index) };
};

export const agentsByPhase = (run: WorkflowRun): (WorkflowPhase & { agents: WorkflowAgent[] })[] => {
  const known = new Set(run.phases.map((phase) => phase.index));
  const loose = run.agents.filter((agent) => !known.has(agent.phase));
  return [
    ...(loose.length ? [{ index: null, title: "", agents: loose }] : []),
    ...run.phases.map((phase) => ({ ...phase, agents: run.agents.filter((agent) => agent.phase === phase.index) })),
  ];
};
