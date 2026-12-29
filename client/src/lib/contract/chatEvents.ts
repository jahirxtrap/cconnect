export type ChatEvent =
  | Ready
  | PermissionMode
  | Generation
  | Rejected
  | Activity
  | AgentState
  | History
  | Stop
  | TerminalOpened
  | AssistantText
  | Media
  | Thinking
  | Working
  | ToolUse
  | Workflow
  | Calls
  | Scheduled
  | ToolResult
  | FileChange
  | Shared
  | Compacting
  | CompactingEnded
  | Status
  | Compact
  | CompactSummary
  | AskText
  | AskWorking
  | AskSession
  | Command
  | Usage
  | SessionInfo
  | Component
  | Reloaded
  | Agent
  | Program
  | TaskRunning
  | TaskProgress
  | AgentResult
  | ThinkingTokens
  | ThinkingTime
  | Hook
  | Notification
  | Notice
  | Mods
  | Commands
  | ModToast
  | ModNotify
  | ModNotifyCancel
  | ModInvalidate
  | ModTree
  | ModReply
  | ModRequest
  | ModFocus
  | ModScroll
  | SessionMessage
  | PluginMessage
  | ScheduledMessage
  | AgentReport
  | Todos
  | Task
  | SessionStarted
  | Result
  | Context
  | CompactLimit
  | RateLimit
  | Cache
  | Anchor
  | Retract
  | Done
  | Interrupted
  | Attached
  | Error
  | ApiError
  | Queued
  | Queue
  | QuickReply
  | Dequeued
  | Taken
  | Requeued
  | ShellOutput
  | ShellExit
  | HistoryChunk
  | Tail
  | InteractionRequest
  | InteractionResolved
  | Pong;

export interface Ready {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "ready";
  session_id?: string | null;
  project?: string | null;
  cwd?: string | null;
  account?: string | null;
  model?: string | null;
  effort?: string | null;
  ultracode?: boolean | null;
  permission_mode?: string | null;
  media?: string | null;
  media_options?: {
    [k: string]: string;
  } | null;
  running: boolean;
  activity?: string | null;
  resident: boolean;
  resumed: boolean;
  stale?: boolean;
  committed_count?: number | null;
  queued: QueuedItem[];
  quick_reply?: boolean;
  agent?: string | null;
  unlocked?: boolean;
}
export interface QueuedItem {
  id?: string | null;
  text?: string;
  attachments?: string[];
  ts?: number | null;
  cli_uuid?: string | null;
  taken?: boolean | null;
  withdrawn?: boolean | null;
  quick_reply?: string | null;
}
export interface PermissionMode {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "permission_mode";
  mode: string;
}
export interface Generation {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "generation";
  account?: string | null;
  model?: string | null;
  effort?: string | null;
  ultracode?: boolean | null;
  permission_mode?: string | null;
  media?: string | null;
  media_options?: {
    [k: string]: string;
  } | null;
}
export interface Rejected {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "rejected";
  request?: string | null;
  id?: string | null;
  message: string;
}
export interface Activity {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "activity";
  state: string;
  resident: boolean;
  awaiting?: "permission" | "question" | "component" | null;
  request?: PermissionRequest | null;
  account?: string | null;
}
export interface PermissionRequest {
  id: string;
  summary: string;
  options: RequestOption[];
}
export interface RequestOption {
  id: string;
  label?: string | null;
}
export interface AgentState {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "agent_state";
  agent?: string | null;
  status?: string | null;
  reason?: string | null;
  detail?: string | null;
  session_id?: string | null;
  title?: string | null;
  options?:
    | {
        [k: string]: unknown;
      }[]
    | null;
  commands?:
    | {
        [k: string]: unknown;
      }[]
    | null;
  usage?: {
    [k: string]: unknown;
  } | null;
  methods?:
    | {
        [k: string]: unknown;
      }[]
    | null;
  signing_in?: unknown;
  login_url?: string | null;
  prompt?: unknown;
  sessions?: {
    [k: string]: unknown;
  } | null;
  logout?: boolean | null;
  info?: {
    [k: string]: unknown;
  } | null;
  accounts?:
    | {
        [k: string]: unknown;
      }[]
    | null;
}
export interface History {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "history";
  items: {
    [k: string]: unknown;
  }[];
  start_index?: number;
  has_more?: boolean;
}
export interface Stop {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "stop";
  reason?: string | null;
  severity?: string | null;
}
export interface TerminalOpened {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "terminal_opened";
  id: string;
  title?: string | null;
  cwd?: string | null;
  shell?: string | null;
  pty?: unknown;
  cols?: number | null;
  rows?: number | null;
  alive?: boolean | null;
  busy?: boolean | null;
  exit_status?: number | null;
  created_at?: number | null;
}
export interface AssistantText {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "assistant_text";
  text: string;
}
/**
 * What one prompt made: first how many files are pending, then, with the same id, their paths.
 */
export interface Media {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "media";
  id: string;
  kind: string;
  prompt: string;
  model: string;
  options?: {
    [k: string]: string;
  };
  pending?: number;
  files?: string[];
  cost?: number | null;
}
export interface Thinking {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "thinking";
  text?: string | null;
  more?: boolean | null;
  label?: boolean | null;
}
export interface Working {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "working";
  id?: string | null;
  tool?: string | null;
  input?: string | null;
  thinking?: boolean | null;
}
export interface ToolUse {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "tool_use";
  id?: string | null;
  name?: string | null;
  mcp?: boolean | null;
  standalone?: boolean;
  input?: string | null;
  result?: string | null;
  result_media?: ResultMedia[] | null;
  ms?: number | null;
  query?: QueryCall | null;
  statements?: QueryStatement[] | null;
  findings?: Finding[] | null;
  sent?: SentMessage | null;
  chat?: string | null;
}
export interface ResultMedia {
  ref: string;
  kind: "image" | "pdf";
}
export interface QueryCall {
  connection: string;
  name: string;
  database?: string | null;
  schema?: string | null;
  sql: string;
  writes: boolean;
  saved: boolean;
}
export interface QueryStatement {
  kind: "rows" | "changed" | "structure" | "done";
  columns?: string[] | null;
  rows?: (string | null)[][] | null;
  affected?: number | null;
  more?: boolean;
  structure?: QueryColumn[] | null;
  changes?: QueryColumnChange[] | null;
  effect?: QueryEffect | null;
}
export interface QueryColumn {
  name: string;
  type: string;
  primary_key: boolean;
  nullable: boolean;
  auto: boolean;
  default?: string | null;
}
export interface QueryColumnChange {
  change: "added" | "removed" | "changed";
  name: string;
  type: string;
  nullable: boolean;
  default?: string | null;
  was_type?: string | null;
}
export interface QueryEffect {
  action: "inserted" | "updated" | "deleted" | "created" | "altered" | "dropped";
  object: string;
  schema?: string | null;
  name: string;
}
export interface Finding {
  file?: string | null;
  line?: number | null;
  summary?: string | null;
  failure_scenario?: string | null;
  severity?: string | null;
  verdict?: string | null;
  outcome?: string | null;
}
export interface SentMessage {
  to?: string | null;
  agent: boolean;
  new: boolean;
  server?: string | null;
  text: string;
  files: string[];
}
export interface Workflow {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "workflow";
  id: string;
  run: WorkflowRun;
}
export interface WorkflowRun {
  name?: string | null;
  description?: string | null;
  status?: string | null;
  duration_ms?: number | null;
  phases: WorkflowPhase[];
  agents: WorkflowAgent[];
}
export interface WorkflowPhase {
  index: number;
  title: string;
}
export interface WorkflowAgent {
  index: number;
  label: string;
  phase?: number | null;
  state: "waiting" | "running" | "done" | "failed";
  model?: string | null;
  tokens?: number | null;
  duration_ms?: number | null;
  step?: string | null;
  prompt?: string | null;
  result?: string | null;
}
/**
 * The calls the chat runs now and the ones held until their turn comes, whole each time.
 */
export interface Calls {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "calls";
  running: string[];
  waiting: string[];
}
/**
 * The prompts the chat's CLI keeps for later, whole each time.
 */
export interface Scheduled {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "scheduled";
  items: ScheduledPrompt[];
}
export interface ScheduledPrompt {
  id: string;
  text: string;
  at?: number | null;
  repeats: boolean;
  paced: boolean;
}
export interface ToolResult {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "tool_result";
  tool_use_id?: string | null;
  content?: string | null;
  media?: ResultMedia[] | null;
  ms?: number | null;
  is_error?: boolean | null;
  blocked_by?: string | null;
  stopped?: "interrupted" | "denied" | null;
  statements?: QueryStatement[] | null;
  chat?: string | null;
  to?: string | null;
}
export interface FileChange {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "file_change";
  id?: string | null;
  name?: string | null;
  path: string;
  diff_lines?: DiffLine[];
  label?: boolean | null;
  cell_id?: string | null;
  edit_mode?: string | null;
}
export interface DiffLine {
  kind: string;
  text: string;
}
export interface Shared {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "shared";
  id?: string | null;
  files: SharedFile[];
}
export interface SharedFile {
  name: string;
  url: string;
}
export interface Compacting {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "compacting";
}
export interface CompactingEnded {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "compacting_ended";
}
/**
 * What the turn is held by; resting says whether a message sent while waiting is taken at once.
 */
export interface Status {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "status";
  kind: string;
  resting?: boolean | null;
  attempt?: number | null;
  max_retries?: number | null;
  retry_delay_ms?: number | null;
  error_status?: number | null;
  error?: string | null;
  no_response?: unknown;
  resets_at?: number | null;
}
export interface Compact {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "compact";
  earlier?: string | null;
  trigger?: string | null;
  pre_tokens?: number | null;
  post_tokens?: number | null;
  summary?: string | null;
}
export interface CompactSummary {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "compact_summary";
  earlier?: string | null;
  trigger?: string | null;
  pre_tokens?: number | null;
  post_tokens?: number | null;
  summary?: string | null;
}
export interface AskText {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "ask_text";
  text: string;
}
export interface AskWorking {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "ask_working";
}
export interface AskSession {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "ask_session";
  session_id: string;
}
export interface Command {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "command";
  markdown: string;
  local?: boolean | null;
}
export interface Usage {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "usage";
  plan?: string | null;
  windows?:
    | {
        [k: string]: unknown;
      }[]
    | null;
  error?: string | null;
  reason?: string | null;
  retry_at?: number | null;
  local?: boolean | null;
}
export interface SessionInfo {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "session_info";
  session_id?: string | null;
  cwd?: string | null;
  account?: string | null;
  email?: string | null;
  plan?: string | null;
  model?: string | null;
  effort?: string | null;
  ultracode?: boolean | null;
  permission_mode?: string | null;
}
export interface Component {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "component";
  block_id?: string | null;
  title?: string | null;
  title_key?: string | null;
  icon?: string | null;
  blocks: {
    [k: string]: unknown;
  }[];
  local?: boolean | null;
}
export interface Reloaded {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "reloaded";
  command: string;
  resident: boolean;
  failed?: boolean | null;
  plugins?: number | null;
  commands?: number | null;
  agents?: number | null;
  mcp_servers?: number | null;
  errors?: number | null;
  held?: boolean | null;
  pending?: boolean | null;
}
export interface Agent {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "agent";
  id?: string | null;
  subagent_type?: string | null;
  description?: string | null;
  model?: string | null;
  effort?: string | null;
  agent?: string | null;
  account?: AgentAccount | null;
}
export interface AgentAccount {
  provider: boolean;
}
export interface Program {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "program";
  id: string;
  name: string;
  description?: string | null;
}
export interface TaskRunning {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "task_running";
  id?: string | null;
  task?: string | null;
  agent?: boolean;
  description?: string | null;
  tokens?: number | null;
  tool_uses?: number | null;
  duration_ms?: number | null;
}
export interface TaskProgress {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "task_progress";
  id?: string | null;
  tokens?: number | null;
  tool_uses?: number | null;
  duration_ms?: number | null;
}
export interface AgentResult {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "agent_result";
  id?: string | null;
  status?: string | null;
  duration_ms?: number | null;
  tokens?: number | null;
  tool_uses?: number | null;
}
export interface ThinkingTokens {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "thinking_tokens";
  tokens: number;
  final?: boolean | null;
}
export interface ThinkingTime {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "thinking_time";
  ms: number;
}
export interface Hook {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "hook";
  event?: string | null;
  matcher?: string | null;
  text: string;
  level?: "warning" | null;
  raw?: boolean;
}
export interface Notification {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "notification";
  text: string;
  result?: string | null;
}
export interface Notice {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "notice";
  name?: string | null;
  text: string;
  key?: "disk_full" | null;
  level?: string | null;
  uuid?: string | null;
  mod_row?: string | null;
}
export interface Mods {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "mods";
  surface: boolean;
  panes: {
    [k: string]: unknown;
  }[];
  shown_id?: string | null;
  focused_id?: string | null;
  focus_requested_id?: string | null;
  status: StatusLine[];
  commands: {
    [k: string]: unknown;
  }[];
  placed?: PlacedRow[];
}
export interface StatusLine {
  plugin: string;
  text?: string | null;
}
export interface PlacedRow {
  plugin: string;
  id: string;
  request_id: string;
  after_uuid?: string | null;
}
export interface Commands {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "commands";
  commands: {
    [k: string]: unknown;
  }[];
}
export interface ModToast {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "mod_toast";
  plugin?: string | null;
  text: string;
  timeout_ms?: number | null;
}
export interface ModNotify {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "mod_notify";
  plugin?: string | null;
  source: string;
  title?: string | null;
  text: string;
  key?: string | null;
  delay_ms?: number | null;
  at?: number | null;
  until_back?: boolean;
}
export interface ModNotifyCancel {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "mod_notify_cancel";
  source: string;
  key?: string | null;
}
export interface ModInvalidate {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "mod_invalidate";
  instances?:
    | {
        [k: string]: unknown;
      }[]
    | null;
}
export interface ModTree {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "mod_tree";
  rid?: number | null;
  component?: string | null;
  instance_id?: string | null;
  tree?: {
    [k: string]: unknown;
  } | null;
  props?: {
    [k: string]: unknown;
  } | null;
  hooked?: boolean | null;
  client_modules?: {
    [k: string]: unknown;
  } | null;
}
export interface ModReply {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "mod_reply";
  rid: number;
  answer?: unknown;
}
export interface ModRequest {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "mod_request";
  id: string;
  kind: string;
  text?: string | null;
  mode?: string | null;
  plugin?: string | null;
  agent_id?: string | null;
}
export interface ModFocus {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "mod_focus";
  component?: string | null;
  instance_id?: string | null;
  plugin?: string | null;
  key?: string | null;
}
export interface ModScroll {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "mod_scroll";
  component?: string | null;
  instance_id?: string | null;
  offset?: number;
  follow_end?: boolean | null;
}
export interface SessionMessage {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "session_message";
  name?: string | null;
  text: string;
  chat?: string | null;
}
export interface PluginMessage {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "plugin_message";
  name?: string | null;
  text: string;
}
export interface ScheduledMessage {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "scheduled_message";
  text: string;
}
export interface AgentReport {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "agent_report";
  name?: string | null;
  text: string;
}
export interface Todos {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "todos";
  items: TodoItem[];
}
export interface TodoItem {
  content: string;
  status: string;
  active_form?: string | null;
}
export interface Task {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "task";
  id: string;
  content?: string | null;
  status?: string | null;
}
export interface SessionStarted {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "session_started";
  session_id?: string | null;
}
export interface Result {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "result";
  session_id?: string | null;
  cost_usd?: number | null;
  is_error?: boolean | null;
}
export interface Context {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "context";
  context_tokens?: number | null;
  context_window?: number | null;
  media_bytes?: number | null;
}
export interface CompactLimit {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "compact_limit";
  model: string;
  compact_at?: number | null;
  context_window?: number | null;
}
export interface RateLimit {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "rate_limit";
  windows: LimitWindow[];
}
export interface LimitWindow {
  id: string;
  percent: number;
  resets_at?: number | null;
  severity?: string | null;
}
export interface Cache {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "cache";
  cache?: {
    [k: string]: unknown;
  } | null;
}
export interface Anchor {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "anchor";
  uuid: string;
}
export interface Retract {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "retract";
  uuids: string[];
  tools: string[];
}
export interface Done {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "done";
}
export interface Interrupted {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "interrupted";
}
export interface Attached {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "attached";
}
export interface Error {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "error";
  message: string;
}
export interface ApiError {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "api_error";
  text: string;
  severity?: string | null;
  resume?: "continue" | "retry" | null;
  uuid?: string | null;
  signed_out?: string | null;
}
export interface Queued {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "queued";
  id?: string | null;
  text: string;
}
export interface Queue {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "queue";
  items: QueuedItem[];
  quick_reply?: boolean;
}
/**
 * Claude's short answer to a message waiting behind the running turn; uuid names its row once written.
 */
export interface QuickReply {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "quick_reply";
  ids: string[];
  uuid?: string | null;
  text: string;
}
export interface Dequeued {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "dequeued";
  ids: (string | null)[];
  text?: string | null;
  uuid?: string | null;
  replaced?: string[];
  reply?: ReplyExcerpt | null;
  joined_replies?: (ReplyExcerpt | null)[];
  quick_reply?: string | null;
  consumed?: number;
  dropped?: boolean;
}
export interface ReplyExcerpt {
  role: string;
  text: string;
  ts?: number | null;
}
/**
 * A queued message the CLI took into a turn, shown before the transcript holds its row.
 */
export interface Taken {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "taken";
  ids: string[];
  text: string;
  replaced?: string[];
  reply?: ReplyExcerpt | null;
  joined_replies?: (ReplyExcerpt | null)[];
  quick_reply?: string | null;
}
/**
 * A taken message a Stop put back in the CLI's queue: it waits again and runs in a later turn.
 */
export interface Requeued {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "requeued";
  ids: string[];
}
export interface ShellOutput {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "shell_output";
  stream: "stdout" | "stderr";
  text: string;
}
export interface ShellExit {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "shell_exit";
  prompt: string;
}
export interface HistoryChunk {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "history_chunk";
  session_id: string;
  items: {
    [k: string]: unknown;
  }[];
  start_index: number;
  has_more: boolean;
  earlier?: string | null;
  earlier_prompts?: string[];
}
export interface Tail {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "tail";
  items: {
    [k: string]: unknown;
  }[];
}
export interface InteractionRequest {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "interaction_request";
  id: string;
  kind: string;
  awaiting: "permission" | "question" | "component";
  tool_name?: string | null;
  tool_kind?: string | null;
  tool_use_id?: string | null;
  input?: string | null;
  summary?: string | null;
  reason?: string | null;
  options?: InteractionOption[];
  free_text?: unknown;
  title?: string | null;
  title_key?: string | null;
  icon?: string | null;
  blocks?: {
    [k: string]: unknown;
  }[];
  submit?: string | null;
  submit_key?: string | null;
  dismiss?: {
    [k: string]: unknown;
  } | null;
  present?: string | null;
  variant?: string | null;
  mod?: {
    [k: string]: unknown;
  } | null;
  block_id?: string | null;
}
export interface InteractionOption {
  id: string;
  label?: string | null;
  description?: string | null;
  preview?: string | null;
  kind?: string | null;
  quick?: boolean;
}
export interface InteractionResolved {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "interaction_resolved";
  id: string;
  option_id?: string | null;
  values?: unknown;
  dismissed?: boolean | null;
}
export interface Pong {
  seq?: number | null;
  ts?: number | null;
  channel?: string | null;
  parent?: string | null;
  before?: string | null;
  replay?: boolean | null;
  type: "pong";
}
