import type { ChatMessage } from "$lib/data/chatModels";
import { joined } from "$lib/data/format";
import { toolHeadline } from "$lib/data/toolInput";
import { plural } from "$lib/i18n/index.svelte";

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

const SHELLS = new Set(["Bash", "PowerShell", "Execute"]);
const UNCOUNTED = new Set(["ToolSearch"]);
const FOLDED = new Set(["Read", "Grep", "Glob", "LS"]);
const SHELL_PARTS = /\s*(?:&&|\|\||[;|])\s*/;
const LISTERS = new Set(["ls", "dir", "Get-ChildItem"]);
const READERS = new Set(["cat", "head", "tail", "Get-Content"]);

const KIND_LABELS: Record<CallKind, string> = {
  reads: "TOOL_GROUP_READS",
  searches: "TOOL_GROUP_SEARCHES",
  listings: "TOOL_GROUP_LISTINGS",
  commands: "TOOL_GROUP_COMMANDS",
  edits: "TOOL_GROUP_EDITS",
  tools: "TOOL_GROUP_TOOLS",
};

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
  if (SHELLS.has(name)) return shellKind(toolHeadline(call.text).text);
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

export const callSummary = (calls: ChatMessage[]): string => {
  const counts = new Map<CallKind, number>();
  for (const call of calls) {
    const kind = isCall(call) ? kindOf(call) : null;
    if (kind) counts.set(kind, (counts.get(kind) ?? 0) + 1);
  }
  return joined(...[...counts].map(([kind, count]) => plural(KIND_LABELS[kind], count, count)));
};

export const runSummary = (run: ToolRun): string =>
  run.kind === "agents" ? plural("AGENTS_COUNT", run.calls.length, run.calls.length) : callSummary(run.calls);
