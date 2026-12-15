import type { ChatMessage, WorkingStep } from "$lib/data/chatModels";
import { formatDuration, joined } from "$lib/data/format";
import { BACKGROUND_ACTIVITY } from "$lib/data/models";
import { SHELL_TOOLS, toolHeadline } from "$lib/data/toolInput";
import { plural, t } from "$lib/i18n/index.svelte";
import { WAITING_TURN, type Running } from "./activityLook";

export type ToolRunKind = "steps" | "scripts" | "agents" | "folded";

type CallKind = "reads" | "searches" | "listings" | "commands" | "edits" | "tools";

export interface ToolRun {
  id: string;
  kind: ToolRunKind;
  anchor: number;
  members: number[];
  rows: ChatMessage[];
  calls: ChatMessage[];
}

const NAMED: Record<string, CallKind> = {
  Read: "reads",
  Grep: "searches",
  Glob: "searches",
  Search: "searches",
  LS: "listings",
  Edit: "edits",
  MultiEdit: "edits",
  Write: "edits",
  NotebookEdit: "edits",
};

const UNCOUNTED = new Set(["ToolSearch"]);
const FOLDED = new Set(["Read", "Grep", "Glob", "LS"]);
const SHELL_PARTS = /\s*(?:&&|\|\||[;|])\s*/;
const LISTERS = new Set(["ls", "dir", "Get-ChildItem"]);
const READERS = new Set(["cat", "head", "tail", "Get-Content"]);

const KIND_LABELS: Record<CallKind, string> = {
  edits: "TOOL_GROUP_EDITS",
  reads: "TOOL_GROUP_READS",
  searches: "TOOL_GROUP_SEARCHES",
  listings: "TOOL_GROUP_LISTINGS",
  commands: "TOOL_GROUP_COMMANDS",
  tools: "TOOL_GROUP_TOOLS",
};

const KIND_ORDER = Object.keys(KIND_LABELS) as CallKind[];

const shellKind = (command: string): CallKind => {
  const programs = command.split(SHELL_PARTS).map((part) => part.trim().split(/\s+/)[0]);
  if (programs.every((program) => LISTERS.has(program))) return "listings";
  if (programs.every((program) => READERS.has(program))) return "reads";
  return "commands";
};

const kindOf = (call: ChatMessage): CallKind | null => {
  if (call.role === "file_change") return "edits";
  const name = call.toolName ?? "";
  if (UNCOUNTED.has(name)) return null;
  if (SHELL_TOOLS.has(name)) return shellKind(toolHeadline(call.text).text);
  return NAMED[name] ?? "tools";
};

const isCall = (message: ChatMessage) => message.role === "tool" || message.role === "file_change";

const stepKind = (message: ChatMessage): ToolRunKind | null => {
  if (message.role === "program") return "scripts";
  if (message.role === "agent") return "agents";
  return message.role === "tool" && !message.toolStandalone && kindOf(message) !== "edits" ? "steps" : null;
};

const foldedKind = (message: ChatMessage): ToolRunKind | null =>
  message.role === "tool" && FOLDED.has(message.toolName ?? "") ? "folded" : null;

const counted = (kind: ToolRunKind, rows: ChatMessage[]) => {
  if (kind === "agents") return rows.filter((row) => row.role === "agent").length > 1;
  if (kind === "scripts") return rows.some((row) => row.role === "program");
  return rows.some((row) => row.role === "tool" && kindOf(row) !== null);
};

const runOf = (kind: ToolRunKind, rows: ChatMessage[]): ToolRun => {
  const calls = rows.filter((row) => row.role !== "thinking" && row.role !== "tool_result");
  const first = calls[0];
  return {
    id: `group:${first.toolUseId ?? first.id}`,
    kind,
    anchor: rows[0].id,
    members: rows.map((row) => row.id),
    rows,
    calls,
  };
};

const runsOf = (messages: ChatMessage[], kindFor: (message: ChatMessage) => ToolRunKind | null, thinkingJoins: boolean): ToolRun[] => {
  const runs: ToolRun[] = [];
  let kind: ToolRunKind | null = null;
  let rows: ChatMessage[] = [];
  let between: ChatMessage[] = [];
  const close = () => {
    if (kind && counted(kind, rows)) runs.push(runOf(kind, rows));
    kind = null;
    rows = [];
  };
  for (const message of messages) {
    const joins = kindFor(message);
    if (joins) {
      if (joins !== kind || (joins === "agents" && between.length)) close();
      if (joins !== "agents" && (rows.length || thinkingJoins)) rows.push(...between);
      between = [];
      kind = joins;
      rows.push(message);
    } else if (message.role === "thinking") {
      between.push(message);
    } else if (message.role === "tool_result" && rows.some((row) => row.toolUseId === message.toolUseId)) {
      rows.push(...between, message);
      between = [];
    } else {
      if (thinkingJoins && kind !== "agents") rows.push(...between);
      close();
      between = [];
    }
  }
  if (thinkingJoins && kind !== "agents") rows.push(...between);
  close();
  return runs;
};

export const stepRuns = (messages: ChatMessage[]): ToolRun[] => runsOf(messages, stepKind, true);

export const foldedRuns = (messages: ChatMessage[]): ToolRun[] => runsOf(messages, foldedKind, false);

export const callSummary = (rows: ChatMessage[], timed: boolean): string => {
  const counts = new Map<CallKind, number>();
  let thought = 0;
  for (const row of rows) {
    if (row.role === "thinking") thought += row.durationMs ?? 0;
    const kind = isCall(row) ? kindOf(row) : null;
    if (kind) counts.set(kind, (counts.get(kind) ?? 0) + 1);
  }
  return joined(
    timed && thought > 0 && t("THOUGHT_FOR", formatDuration(thought)),
    ...KIND_ORDER.flatMap((kind) => {
      const count = counts.get(kind) ?? 0;
      return count ? [plural(KIND_LABELS[kind], count, count)] : [];
    }),
  );
};

const lastPart = (path: string) => path.split(/[\\/]/).pop() || path;

const named = (tool: string | null, target: string) => [tool ?? t("TOOLS"), target].filter(Boolean).join(": ");

const stepLabel = (tool: string | null, input: string): string => {
  const { text, path } = toolHeadline(input, tool);
  return named(tool, path ? lastPart(text) : text);
};

export const currentStep = (rows: ChatMessage[]): string | null => {
  const last = rows.findLast((row) => row.role !== "tool_result");
  if (!last) return null;
  if (last.role === "thinking") return t("THINKING");
  if (last.role === "file_change") return named(last.toolName, last.path ? lastPart(last.path) : "");
  if (last.role === "program") return last.text || null;
  return stepLabel(last.toolName, last.text);
};

export const workingLabel = (step: WorkingStep | null): string | null => {
  if (step?.thinking) return t("THINKING");
  return step?.tool ? stepLabel(step.tool, step.input) : null;
};

export type RowRunning = (row: ChatMessage, last: boolean) => Running;

export const runningOf = (ids: string[], pendingIds: string[], backgroundIds: string[]): Running => {
  if (ids.some((id) => pendingIds.includes(id))) return true;
  return ids.some((id) => backgroundIds.includes(id)) && BACKGROUND_ACTIVITY;
};

export const runningIn = (rows: ChatMessage[], pendingIds: string[], backgroundIds: string[]): Running => {
  const calls = rows.flatMap((row) => [row, ...row.children]);
  const idsOf = (waiting: boolean) => calls.flatMap((row) => (row.toolUseId && row.waiting === waiting ? [row.toolUseId] : []));
  return runningOf(idsOf(false), pendingIds, backgroundIds) || (runningOf(idsOf(true), pendingIds, []) && WAITING_TURN);
};

export const startedRows = (rows: ChatMessage[], pendingIds: string[], backgroundIds: string[]): ChatMessage[] =>
  rows.filter((row) => ![false, WAITING_TURN].includes(runningIn([row], pendingIds, backgroundIds)));

export const thought = (row: ChatMessage): boolean => row.role === "thinking" && row.durationMs !== null;

export const rowRunning =
  (pendingIds: string[], backgroundIds: string[], active: boolean): RowRunning =>
  (row, last) =>
    row.toolUseId ? runningIn([row], pendingIds, backgroundIds) : active && last && row.role === "thinking" && !thought(row);

export const runSummary = (run: ToolRun, timed: boolean): string =>
  run.kind === "agents" ? plural("AGENTS_COUNT", run.calls.length) : callSummary(run.rows, timed);
