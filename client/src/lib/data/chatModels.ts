import type { ResultMedia as MediaRef } from "$lib/contract/chatEvents";
import type { ColumnShape } from "./databaseModels";
import type { Finding } from "./findings";
import type { ModDrawn } from "./modModels";
import type { ReplyExcerpts } from "./replyTo";
import type { SentMessage } from "./sentMessage";
import type { ShellRun } from "./shellPrompt";
import type { Usage } from "./usageWindows";
import { flag, list, number, record, strings, text, type Wire } from "./wire";
import type { WorkflowRun } from "./workflowRun";

export type Role =
  | "user"
  | "assistant"
  | "thinking"
  | "working"
  | "tool"
  | "tool_result"
  | "summary"
  | "interaction"
  | "file_change"
  | "shared"
  | "media"
  | "compact"
  | "system"
  | "api_error"
  | "info"
  | "interrupted"
  | "plan"
  | "agent"
  | "program"
  | "notification"
  | "notice"
  | "hook"
  | "session_message"
  | "plugin_message"
  | "scheduled_message"
  | "agent_report"
  | "usage"
  | "session_info";

export type SendStatus = "sent" | "lost" | "error";

export type ConnectionState = "connecting" | "connected" | "disconnected";

export type DiffKind = "header" | "hunk" | "add" | "del" | "ctx";

export interface DiffLine {
  kind: DiffKind;
  text: string;
}

export interface NotebookCell {
  cellId: string | null;
  editMode: string;
}

export type ResultMedia = Omit<MediaRef, "ref"> & { url: string };

export interface SharedFile {
  name: string;
  url: string;
}

export interface QueryCall {
  connection: string;
  name: string;
  database: string | null;
  schema: string | null;
  sql: string;
  writes: boolean;
  saved: boolean;
}

export type StatementKind = "rows" | "changed" | "structure" | "done";

export interface StatementEffect {
  action: string;
  object: string;
  schema: string | null;
  name: string;
}

export type ColumnChangeKind = "added" | "removed" | "changed";

export interface ColumnChange {
  change: ColumnChangeKind;
  name: string;
  type: string;
  nullable: boolean;
  default: string | null;
  wasType: string | null;
}

export interface QueryStatement {
  kind: StatementKind;
  columns: string[] | null;
  rows: (string | null)[][] | null;
  affected: number | null;
  more: boolean;
  structure: ColumnShape[] | null;
  changes: ColumnChange[] | null;
  effect: StatementEffect | null;
}

export interface GalleryFile extends SharedFile {
  poster?: string | null;
}

export interface CompactData {
  trigger: string | null;
  preTokens: number | null;
  postTokens: number | null;
  summary: string;
}

export interface AgentResult {
  status: string | null;
  durationMs: number | null;
  tokens: number | null;
  toolUses: number | null;
}

export const AGENT_LAUNCHED = "async_launched";

export const WAITING_STATUS = "waiting";

export interface WorkingStep {
  tool: string | null;
  input: string;
  thinking: boolean;
}

export interface AgentRun {
  model: string | null;
  effort: string | null;
  agent: string | null;
  account: { provider: boolean } | null;
}

export interface CurrentSession {
  sessionId: string | null;
  cwd: string | null;
  account: string | null;
  email: string | null;
  plan: string | null;
  model: string | null;
  effort: string | null;
  ultracode: boolean;
  permissionMode: string | null;
}

export interface InteractionOption {
  id: string;
  label: string | null;
  description: string | null;
  preview: string | null;
  quick: boolean;
}

export const OPTION_LABEL_KEYS: Record<string, string> = {
  allow: "PERMISSION_ALLOW",
  allow_always: "PERMISSION_ALLOW_ALWAYS",
  deny: "PERMISSION_DENY",
  different: "PERMISSION_DIFFERENT",
  enable: "MOD_HOT_RELOAD_ENABLE",
  decline: "MOD_HOT_RELOAD_DECLINE",
  explain: "MOD_HOT_RELOAD_EXPLAIN",
  deliver: "PERMISSION_ALLOW",
  drop: "PERMISSION_DENY",
  gone: "PEER_GONE",
};

export const IN_CHAT_OPTIONS: ReadonlySet<string> = new Set(["different", "explain"]);


export const VALUE_SEPARATOR = "\u001F";

export interface ComponentConfirm {
  title: string | null;
  text: string;
  confirmLabel: string | null;
}

export interface ComponentCondition {
  id: string;
  equals: string | null;
  oneOf: string[] | null;
  truthy: boolean | null;
}

export interface ComponentOption {
  value: string;
  label: string;
  description: string | null;
  preview: string | null;
  style: string | null;
  icon: string | null;
  labelKey: string | null;
  confirm: ComponentConfirm | null;
}

export type ComponentType =
  | "text"
  | "select"
  | "input"
  | "toggle"
  | "buttons"
  | "preview"
  | "page"
  | "group"
  | "notes"
  | "bar"
  | "slider"
  | "color"
  | "path"
  | "file";

export interface ComponentElement {
  type: ComponentType;
  id: string | null;
  label: string | null;
  text: string | null;
  textKey: string | null;
  placeholder: string | null;
  placeholderKey: string | null;
  value: string | null;
  checked: boolean;
  multiline: boolean;
  lines: number | null;
  secret: boolean;
  multiple: boolean;
  required: boolean;
  color: string | null;
  alertAbove: number | null;
  alertBelow: number | null;
  severity: string | null;
  showIf: ComponentCondition | null;
  format: string | null;
  display: string | null;
  min: number | null;
  max: number | null;
  step: number | null;
  minLength: number | null;
  maxLength: number | null;
  pattern: string | null;
  error: string | null;
  open: boolean;
  pick: string | null;
  start: string | null;
  accept: string | null;
  options: ComponentOption[];
  block: string | null;
  blocks: ComponentElement[];
}

export interface InteractionRequest {
  requestId: string;
  kind: string;
  reason: string | null;
  options: InteractionOption[];
  title: string | null;
  titleKey: string | null;
  icon: string | null;
  blocks: ComponentElement[];
  submitLabel: string | null;
  submitKey: string | null;
  dismiss: ComponentOption | null;
  present: string | null;
  variant: string | null;
  mod: InteractionMod | null;
}

export interface InteractionData extends InteractionRequest {
  resolved: string | null;
  submitted: boolean;
  declined: boolean;
  activePage: number;
  dismissedBy: string | null;
  values: Record<string, string>;
}

export interface InteractionMod {
  instanceId: string;
  props: Record<string, unknown>;
  drawn: ModDrawn;
}

const RESUMES = ["continue", "retry"] as const;

export type Resume = (typeof RESUMES)[number];

export const resumeOf = (value: unknown): Resume | null =>
  RESUMES.find((resume) => resume === value) ?? null;

export const MEDIA_KINDS = ["image", "video", "audio"] as const;

export type MediaKind = (typeof MEDIA_KINDS)[number];

export const mediaKindOf = (value: unknown): MediaKind | null => MEDIA_KINDS.find((kind) => kind === value) ?? null;

export interface MediaChoice {
  kind: MediaKind;
  model: string;
  options: Record<string, string>;
}

const sameOptions = (one: Record<string, string>, other: Record<string, string>): boolean =>
  Object.keys({ ...one, ...other }).every((key) => one[key] === other[key]);

export const sameMedia = (one: MediaChoice | null, other: MediaChoice | null): boolean =>
  one === other || (!!one && !!other && one.kind === other.kind && one.model === other.model && sameOptions(one.options, other.options));

export const mediaOptionsOf = (value: unknown): Record<string, string> =>
  value && typeof value === "object" ? Object.fromEntries(Object.entries(value).map(([key, item]) => [key, String(item)])) : {};

export interface Generated {
  kind: MediaKind;
  prompt: string;
  model: string;
  options: Record<string, string>;
  pending: number;
  files: string[];
  cost: number | null;
}

export const generatedOf = (raw: Wire): Generated => ({
  kind: mediaKindOf(raw.kind) ?? "image",
  prompt: text(raw, "prompt") ?? "",
  model: text(raw, "model") ?? "",
  options: mediaOptionsOf(raw.options),
  pending: number(raw, "pending") ?? 0,
  files: Array.isArray(raw.files) ? raw.files.map(String) : [],
  cost: number(raw, "cost"),
});

export interface ChatMessage {
  id: number;
  role: Role;
  text: string;
  toolName: string | null;
  toolMcp: boolean;
  toolStandalone: boolean;
  toolChat: string | null;
  toolUseId: string | null;
  interaction: InteractionData | null;
  path: string | null;
  diffLines: DiffLine[] | null;
  notebookCell: NotebookCell | null;
  files: SharedFile[] | null;
  generated: Generated | null;
  query: QueryCall | null;
  statements: QueryStatement[] | null;
  findings: Finding[] | null;
  sent: SentMessage | null;
  workflow: WorkflowRun | null;
  compact: CompactData | null;
  agentRun: AgentRun | null;
  agentResult: AgentResult | null;
  thinkingTokens: number | null;
  durationMs: number | null;
  toolFailed: boolean;
  toolBlockedBy: string | null;
  toolStopped: string | null;
  sourceIndex: number;
  labelOnly: boolean;
  rawOutput: boolean;
  result: string | null;
  resultMedia: ResultMedia[] | null;
  resume: Resume | "resend" | null;
  ephemeral: boolean;
  attachments: string[] | null;
  images: string[] | null;
  timestamp: number | null;
  children: ChatMessage[];
  sendStatus: SendStatus;
  usage: Usage | null;
  currentSession: CurrentSession | null;
  uuid: string | null;
  beforeCompaction: string | null;
  shell: ShellRun | null;
  replies: ReplyExcerpts;
  quickReply: string | null;
  queued: string | null;
  workingStep: WorkingStep | null;
}

export interface TodoItem {
  id: string | null;
  content: string;
  status: string;
  activeForm: string;
}

export interface LiveCalls {
  running: string[];
  waiting: string[];
}

export const NO_CALLS: LiveCalls = { running: [], waiting: [] };

export interface ScheduledPrompt {
  id: string;
  text: string;
  at: number | null;
  repeats: boolean;
  paced: boolean;
}

export interface BackgroundTask {
  id: string;
  agentId: string | null;
  startedAt: number;
  description: string | null;
  tokens: number | null;
  toolUses: number | null;
  durationMs: number | null;
}

export interface UploadProgress {
  readonly progress: number;
}

export interface QueuedMessage {
  id: string;
  text: string;
  attachments: string[];
  upload: UploadProgress | null;
  quickReply: string | null;
}

export const sharedFilesFrom = (value: unknown): SharedFile[] =>
  (Array.isArray(value) ? value : [])
    .map((item) => (item && typeof item === "object" ? (item as Record<string, unknown>) : {}))
    .map((item) => ({ name: String(item.name ?? ""), url: String(item.url ?? "") }))
    .filter((file) => file.name !== "" && file.url !== "");

export const queryOf = (raw: Wire): QueryCall | null => {
  const call = record(raw, "query");
  const sql = text(call, "sql");
  return sql === null
    ? null
    : {
        connection: text(call, "connection") ?? "",
        name: text(call, "name") ?? "",
        database: text(call, "database"),
        schema: text(call, "schema"),
        sql,
        writes: flag(call, "writes"),
        saved: flag(call, "saved"),
      };
};

const cellsOf = (row: unknown): (string | null)[] =>
  Array.isArray(row) ? row.map((cell) => (typeof cell === "string" ? cell : null)) : [];

const STATEMENT_KINDS: StatementKind[] = ["rows", "changed", "structure", "done"];

const statementColumnOf = (raw: Wire): ColumnShape => ({
  name: text(raw, "name") ?? "",
  type: text(raw, "type") ?? "",
  primaryKey: flag(raw, "primary_key"),
  nullable: flag(raw, "nullable"),
  auto: flag(raw, "auto"),
  default: text(raw, "default"),
});

const COLUMN_CHANGE_KINDS: ColumnChangeKind[] = ["added", "removed", "changed"];

const columnChangeOf = (raw: Wire): ColumnChange => ({
  change: COLUMN_CHANGE_KINDS.find((kind) => kind === raw.change) ?? "changed",
  name: text(raw, "name") ?? "",
  type: text(raw, "type") ?? "",
  nullable: flag(raw, "nullable"),
  default: text(raw, "default"),
  wasType: text(raw, "was_type"),
});

const effectOf = (raw: Wire): StatementEffect | null => {
  const action = text(raw, "action");
  return action ? { action, object: text(raw, "object") ?? "", schema: text(raw, "schema"), name: text(raw, "name") ?? "" } : null;
};

export const statementsOf = (raw: Wire): QueryStatement[] | null =>
  Array.isArray(raw.statements)
    ? list(raw, "statements").map((item) => ({
        kind: STATEMENT_KINDS.find((kind) => kind === item.kind) ?? "done",
        columns: Array.isArray(item.columns) ? strings(item, "columns") : null,
        rows: Array.isArray(item.rows) ? item.rows.map(cellsOf) : null,
        affected: number(item, "affected"),
        more: flag(item, "more"),
        structure: Array.isArray(item.structure) ? list(item, "structure").map(statementColumnOf) : null,
        changes: Array.isArray(item.changes) ? list(item, "changes").map(columnChangeOf) : null,
        effect: effectOf(record(item, "effect")),
      }))
    : null;

export const diffKindOf = (value: string | null | undefined): DiffKind =>
  value === "header" || value === "hunk" || value === "add" || value === "del" ? value : "ctx";

export const notebookCellOf = (raw: Wire): NotebookCell | null => {
  const editMode = text(raw, "edit_mode");
  return editMode ? { cellId: text(raw, "cell_id"), editMode } : null;
};

const NESTED = new Set<ComponentType>(["page", "group"]);

export const componentLeaves = (blocks: ComponentElement[]): ComponentElement[] =>
  blocks.flatMap((element) => (NESTED.has(element.type) ? componentLeaves(element.blocks) : [element]));

export const componentAnswerable = (blocks: ComponentElement[]): boolean =>
  blocks.some((element) =>
    NESTED.has(element.type) ? componentAnswerable(element.blocks) : element.type === "buttons" || !!element.id,
  );

const answered = (raw: string): boolean => raw !== "" && raw !== "false";

export const componentHidden = (element: ComponentElement, values: Record<string, string>): boolean => {
  const rule = element.showIf;
  if (!rule) return false;
  const raw = values[rule.id] ?? "";
  const parts = raw.split(VALUE_SEPARATOR).filter(Boolean);
  if (rule.equals !== null) return !parts.includes(rule.equals);
  if (rule.oneOf !== null) return !parts.some((part) => rule.oneOf!.includes(part));
  if (rule.truthy !== null) return rule.truthy ? !answered(raw) : answered(raw);
  return false;
};

const matches = (pattern: string, value: string): boolean => {
  try {
    return new RegExp(pattern).test(value);
  } catch {
    return true;
  }
};

export const componentInvalid = (element: ComponentElement, values: Record<string, string>): boolean => {
  if (element.type === "buttons" || element.type === "notes" || !element.id) return false;
  const raw = values[element.id] ?? "";
  if (!raw) return element.required;
  if (element.format === "number") {
    const value = Number(raw);
    if (Number.isNaN(value)) return true;
    if (element.min !== null && value < element.min) return true;
    if (element.max !== null && value > element.max) return true;
    return false;
  }
  if (element.type !== "input") return false;
  if (element.minLength !== null && raw.length < element.minLength) return true;
  if (element.maxLength !== null && raw.length > element.maxLength) return true;
  return element.pattern !== null && !matches(element.pattern, raw);
};

export const componentHiddenIds = (
  blocks: ComponentElement[],
  values: Record<string, string>,
  inherited = false,
): Set<string> => {
  const out = new Set<string>();
  for (const element of blocks) {
    const hidden = inherited || componentHidden(element, values);
    if (element.blocks.length) {
      for (const id of componentHiddenIds(element.blocks, values, hidden)) out.add(id);
    } else if (hidden && element.id) {
      out.add(element.id);
    }
  }
  return out;
};

export const componentValues = (
  blocks: ComponentElement[],
  values: Record<string, string>,
): Record<string, string> => {
  const hidden = componentHiddenIds(blocks, values);
  return Object.fromEntries(
    Object.entries(values).filter(([key, value]) => value !== "" && !hidden.has(key)),
  );
};

export const componentBlocked = (blocks: ComponentElement[], values: Record<string, string>): boolean =>
  blocks.some((element) => {
    if (componentHidden(element, values)) return false;
    if (element.type === "page") {
      const fields = componentLeaves(element.blocks).filter(
        (item) => item.type !== "notes" && !componentHidden(item, values),
      );
      if (element.required && !fields.some((item) => values[item.id ?? ""])) return true;
      return componentBlocked(element.blocks, values);
    }
    if (element.type === "group") return componentBlocked(element.blocks, values);
    return componentInvalid(element, values);
  });

export const holdsTool = (item: ChatMessage, toolUseId: string): boolean =>
  item.toolUseId === toolUseId || item.children.some((child) => holdsTool(child, toolUseId));

export const quotedRow = (items: ChatMessage[], id: string): ChatMessage | null => {
  for (const item of items) {
    const found = item.uuid === id || item.toolUseId === id ? item : quotedRow(item.children, id);
    if (found) return found;
  }
  return null;
};

export const withoutRows = (items: ChatMessage[], uuids: ReadonlySet<string>, tools: ReadonlySet<string>): ChatMessage[] =>
  items.flatMap((item) => {
    if ((item.uuid && uuids.has(item.uuid)) || (item.toolUseId && tools.has(item.toolUseId))) return [];
    if (!item.children.length) return [item];
    const children = withoutRows(item.children, uuids, tools);
    return children.length === item.children.length ? [item] : [{ ...item, children }];
  });

export const isPending = (data: InteractionData): boolean =>
  data.kind === "component"
    ? componentAnswerable(data.blocks) && !(data.submitted || data.declined)
    : data.resolved === null;

export const pendingAsk = (messages: ChatMessage[]): number | null => {
  const last = messages.at(-1);
  return last?.role === "interaction" && last.interaction && isPending(last.interaction) ? last.id : null;
};

export const emptyInteraction = (requestId: string, kind: string): InteractionData => ({
  requestId,
  kind,
  reason: null,
  options: [],
  title: null,
  titleKey: null,
  icon: null,
  resolved: null,
  submitted: false,
  declined: false,
  activePage: 0,
  blocks: [],
  submitLabel: null,
  submitKey: null,
  dismiss: null,
  present: null,
  variant: null,
  mod: null,
  dismissedBy: null,
  values: {},
});

export const message = (id: number, role: Role, patch: Partial<ChatMessage> = {}): ChatMessage => ({
  id,
  role,
  text: "",
  toolName: null,
  toolMcp: false,
  toolStandalone: false,
  toolChat: null,
  toolUseId: null,
  interaction: null,
  path: null,
  diffLines: null,
  notebookCell: null,
  files: null,
  generated: null,
  query: null,
  statements: null,
  findings: null,
  sent: null,
  workflow: null,
  compact: null,
  agentRun: null,
  agentResult: null,
  thinkingTokens: null,
  durationMs: null,
  toolFailed: false,
  toolBlockedBy: null,
  toolStopped: null,
  sourceIndex: -1,
  labelOnly: false,
  rawOutput: false,
  result: null,
  resultMedia: null,
  resume: null,
  ephemeral: false,
  attachments: null,
  images: null,
  timestamp: Date.now(),
  children: [],
  sendStatus: "sent",
  usage: null,
  currentSession: null,
  uuid: null,
  beforeCompaction: null,
  shell: null,
  replies: {},
  quickReply: null,
  queued: null,
  workingStep: null,
  ...patch,
});
