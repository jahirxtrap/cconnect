"""Outbound WebSocket events of the chat channel, the contract the app's types are generated from."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, WithJsonSchema

Unknown = Annotated[Any, WithJsonSchema({"tsType": "unknown"})]

Awaiting = Literal["permission", "question", "component"]


class Shape(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Event(Shape):
    seq: int | None = None
    ts: int | None = None
    channel: str | None = None
    parent: str | None = None
    before: str | None = None
    replay: bool | None = None


class QueuedItem(Shape):
    id: str | None = None
    text: str = ""
    attachments: list[str] = []
    ts: int | None = None
    cli_uuid: str | None = None
    taken: bool | None = None
    withdrawn: bool | None = None
    quick_reply: str | None = None


class ReplyExcerpt(Shape):
    role: str
    text: str
    ts: int | None = None


class DiffLine(Shape):
    kind: str
    text: str


class SharedFile(Shape):
    name: str
    url: str


class QueryCall(Shape):
    connection: str
    name: str
    database: str | None = None
    schema_name: str | None = Field(default=None, alias="schema")
    sql: str
    writes: bool
    saved: bool


class QueryColumn(Shape):
    name: str
    type: str
    primary_key: bool
    nullable: bool
    auto: bool
    default: str | None = None


class QueryEffect(Shape):
    action: Literal["inserted", "updated", "deleted", "created", "altered", "dropped"]
    object: str
    schema_name: str | None = Field(default=None, alias="schema")
    name: str


class QueryColumnChange(Shape):
    change: Literal["added", "removed", "changed"]
    name: str
    type: str
    nullable: bool
    default: str | None = None
    was_type: str | None = None


class QueryStatement(Shape):
    kind: Literal["rows", "changed", "structure", "done"]
    columns: list[str] | None = None
    rows: list[list[str | None]] | None = None
    affected: int | None = None
    more: bool = False
    structure: list[QueryColumn] | None = None
    changes: list[QueryColumnChange] | None = None
    effect: QueryEffect | None = None


class Finding(Shape):
    file: str | None = None
    line: int | None = None
    summary: str | None = None
    failure_scenario: str | None = None
    severity: str | None = None
    verdict: str | None = None
    outcome: str | None = None


class SentMessage(Shape):
    to: str | None = None
    agent: bool
    new: bool
    server: str | None = None
    text: str
    files: list[str]


class WorkflowPhase(Shape):
    index: int
    title: str


class WorkflowAgent(Shape):
    index: int
    label: str
    phase: int | None = None
    state: Literal["waiting", "running", "done", "failed"]
    model: str | None = None
    tokens: int | None = None
    duration_ms: int | None = None
    step: str | None = None
    prompt: str | None = None
    result: str | None = None


class WorkflowRun(Shape):
    name: str | None = None
    description: str | None = None
    status: str | None = None
    duration_ms: int | None = None
    phases: list[WorkflowPhase]
    agents: list[WorkflowAgent]


class TodoItem(Shape):
    content: str
    status: str
    active_form: str | None = None


class LimitWindow(Shape):
    id: str
    percent: float
    resets_at: int | None = None
    severity: str | None = None


class StatusLine(Shape):
    plugin: str
    text: str | None = None


class ResultMedia(Shape):
    ref: str
    kind: Literal["image", "pdf"]


class PlacedRow(Shape):
    plugin: str
    id: str
    request_id: str
    after_uuid: str | None = None


class InteractionOption(Shape):
    id: str
    label: str | None = None
    description: str | None = None
    preview: str | None = None
    kind: str | None = None
    quick: bool = False


class AgentAccount(Shape):
    provider: bool


class Ready(Event):
    type: Literal["ready"]
    session_id: str | None = None
    project: str | None = None
    cwd: str | None = None
    account: str | None = None
    model: str | None = None
    effort: str | None = None
    ultracode: bool | None = None
    permission_mode: str | None = None
    media: str | None = None
    media_options: dict[str, str] | None = None
    running: bool
    activity: str | None = None
    resident: bool
    resumed: bool
    stale: bool = False
    committed_count: int | None = None
    queued: list[QueuedItem]
    quick_reply: bool = False
    agent: str | None = None
    unlocked: bool = False


class PermissionMode(Event):
    type: Literal["permission_mode"]
    mode: str


class Generation(Event):
    type: Literal["generation"]
    account: str | None = None
    model: str | None = None
    effort: str | None = None
    ultracode: bool | None = None
    permission_mode: str | None = None
    media: str | None = None
    media_options: dict[str, str] | None = None


class Rejected(Event):
    type: Literal["rejected"]
    request: str | None = None
    id: str | None = None
    message: str


class RequestOption(Shape):
    id: str
    label: str | None = None


class PermissionRequest(Shape):
    id: str
    summary: str
    options: list[RequestOption]


class Activity(Event):
    type: Literal["activity"]
    state: str
    resident: bool
    awaiting: Awaiting | None = None
    request: PermissionRequest | None = None
    account: str | None = None


class AgentState(Event):
    type: Literal["agent_state"]
    agent: str | None = None
    status: str | None = None
    reason: str | None = None
    detail: str | None = None
    session_id: str | None = None
    title: str | None = None
    options: list[dict] | None = None
    commands: list[dict] | None = None
    usage: dict | None = None
    methods: list[dict] | None = None
    signing_in: Unknown = None
    login_url: str | None = None
    prompt: Unknown = None
    sessions: dict | None = None
    logout: bool | None = None
    info: dict | None = None
    accounts: list[dict] | None = None


class History(Event):
    type: Literal["history"]
    items: list[dict]
    start_index: int = 0
    has_more: bool = False


class Stop(Event):
    type: Literal["stop"]
    reason: str | None = None
    severity: str | None = None


class TerminalOpened(Event):
    type: Literal["terminal_opened"]
    id: str
    title: str | None = None
    cwd: str | None = None
    shell: str | None = None
    pty: Unknown = None
    cols: int | None = None
    rows: int | None = None
    alive: bool | None = None
    busy: bool | None = None
    exit_status: int | None = None
    created_at: float | None = None


class AssistantText(Event):
    type: Literal["assistant_text"]
    text: str


class Thinking(Event):
    type: Literal["thinking"]
    text: str | None = None
    more: bool | None = None
    label: bool | None = None


class Working(Event):
    type: Literal["working"]
    id: str | None = None
    tool: str | None = None
    input: str | None = None
    thinking: bool | None = None


class ToolUse(Event):
    type: Literal["tool_use"]
    id: str | None = None
    name: str | None = None
    mcp: bool | None = None
    standalone: bool = False
    input: str | None = None
    result: str | None = None
    result_media: list[ResultMedia] | None = None
    ms: int | None = None
    query: QueryCall | None = None
    statements: list[QueryStatement] | None = None
    findings: list[Finding] | None = None
    sent: SentMessage | None = None
    chat: str | None = None


class Workflow(Event):
    type: Literal["workflow"]
    id: str
    run: WorkflowRun


class Calls(Event):
    """The calls the chat runs now and the ones held until their turn comes, whole each time."""
    type: Literal["calls"]
    running: list[str]
    waiting: list[str]


class ScheduledPrompt(Shape):
    id: str
    text: str
    at: int | None = None
    repeats: bool
    paced: bool


class Scheduled(Event):
    """The prompts the chat's CLI keeps for later, whole each time."""
    type: Literal["scheduled"]
    items: list[ScheduledPrompt]


class ToolResult(Event):
    type: Literal["tool_result"]
    tool_use_id: str | None = None
    content: str | None = None
    media: list[ResultMedia] | None = None
    ms: int | None = None
    is_error: bool | None = None
    blocked_by: str | None = None
    stopped: Literal["interrupted", "denied"] | None = None
    statements: list[QueryStatement] | None = None
    chat: str | None = None
    to: str | None = None


class FileChange(Event):
    type: Literal["file_change"]
    id: str | None = None
    name: str | None = None
    path: str
    diff_lines: list[DiffLine] = []
    label: bool | None = None
    cell_id: str | None = None
    edit_mode: str | None = None


class Shared(Event):
    type: Literal["shared"]
    id: str | None = None
    files: list[SharedFile]


class Media(Event):
    """What one prompt made: first how many files are pending, then, with the same id, their paths."""

    type: Literal["media"]
    id: str
    kind: str
    prompt: str
    model: str
    options: dict[str, str] = {}
    pending: int = 0
    files: list[str] = []
    cost: float | None = None


class Compacting(Event):
    type: Literal["compacting"]


class CompactingEnded(Event):
    type: Literal["compacting_ended"]


class Status(Event):
    """What the turn is held by; resting says whether a message sent while waiting is taken at once."""

    type: Literal["status"]
    kind: str
    resting: bool | None = None
    attempt: int | None = None
    max_retries: int | None = None
    retry_delay_ms: float | None = None
    error_status: int | None = None
    error: str | None = None
    no_response: Unknown = None
    resets_at: float | None = None


class Compact(Event):
    type: Literal["compact"]
    earlier: str | None = None
    trigger: str | None = None
    pre_tokens: int | None = None
    post_tokens: int | None = None
    summary: str | None = None


class CompactSummary(Event):
    type: Literal["compact_summary"]
    earlier: str | None = None
    trigger: str | None = None
    pre_tokens: int | None = None
    post_tokens: int | None = None
    summary: str | None = None


class AskText(Event):
    type: Literal["ask_text"]
    text: str


class AskWorking(Event):
    type: Literal["ask_working"]


class AskSession(Event):
    type: Literal["ask_session"]
    session_id: str


class Command(Event):
    type: Literal["command"]
    markdown: str
    local: bool | None = None


class Usage(Event):
    type: Literal["usage"]
    plan: str | None = None
    windows: list[dict] | None = None
    error: str | None = None
    reason: str | None = None
    retry_at: int | None = None
    local: bool | None = None


class SessionInfo(Event):
    type: Literal["session_info"]
    session_id: str | None = None
    cwd: str | None = None
    account: str | None = None
    email: str | None = None
    plan: str | None = None
    model: str | None = None
    effort: str | None = None
    ultracode: bool | None = None
    permission_mode: str | None = None


class Component(Event):
    type: Literal["component"]
    block_id: str | None = None
    title: str | None = None
    title_key: str | None = None
    icon: str | None = None
    blocks: list[dict]
    local: bool | None = None


class Reloaded(Event):
    type: Literal["reloaded"]
    command: str
    resident: bool
    failed: bool | None = None
    plugins: int | None = None
    commands: int | None = None
    agents: int | None = None
    mcp_servers: int | None = None
    errors: int | None = None
    held: bool | None = None
    pending: bool | None = None


class Agent(Event):
    type: Literal["agent"]
    id: str | None = None
    subagent_type: str | None = None
    description: str | None = None
    model: str | None = None
    effort: str | None = None
    agent: str | None = None
    account: AgentAccount | None = None


class Program(Event):
    type: Literal["program"]
    id: str
    name: str
    description: str | None = None


class TaskRunning(Event):
    type: Literal["task_running"]
    id: str | None = None
    task: str | None = None
    agent: bool = False
    description: str | None = None
    tokens: int | None = None
    tool_uses: int | None = None
    duration_ms: int | None = None


class TaskProgress(Event):
    type: Literal["task_progress"]
    id: str | None = None
    tokens: int | None = None
    tool_uses: int | None = None
    duration_ms: int | None = None


class AgentResult(Event):
    type: Literal["agent_result"]
    id: str | None = None
    status: str | None = None
    duration_ms: int | None = None
    tokens: int | None = None
    tool_uses: int | None = None


class ThinkingTokens(Event):
    type: Literal["thinking_tokens"]
    tokens: int
    final: bool | None = None


class ThinkingTime(Event):
    type: Literal["thinking_time"]
    ms: int


class Hook(Event):
    type: Literal["hook"]
    event: str | None = None
    matcher: str | None = None
    text: str
    level: Literal["warning"] | None = None
    raw: bool = False


class Notification(Event):
    type: Literal["notification"]
    text: str
    result: str | None = None


class Notice(Event):
    type: Literal["notice"]
    name: str | None = None
    text: str
    key: Literal["disk_full"] | None = None
    level: str | None = None
    uuid: str | None = None
    mod_row: str | None = None


class Mods(Event):
    type: Literal["mods"]
    surface: bool
    panes: list[dict]
    shown_id: str | None = None
    focused_id: str | None = None
    focus_requested_id: str | None = None
    status: list[StatusLine]
    commands: list[dict]
    placed: list[PlacedRow] = []


class Commands(Event):
    type: Literal["commands"]
    commands: list[dict]


class ModToast(Event):
    type: Literal["mod_toast"]
    plugin: str | None = None
    text: str
    timeout_ms: int | None = None


class ModNotify(Event):
    type: Literal["mod_notify"]
    plugin: str | None = None
    source: str
    title: str | None = None
    text: str
    key: str | None = None
    delay_ms: int | None = None
    at: int | None = None
    until_back: bool = False


class ModNotifyCancel(Event):
    type: Literal["mod_notify_cancel"]
    source: str
    key: str | None = None


class ModInvalidate(Event):
    type: Literal["mod_invalidate"]
    instances: list[dict] | None = None


class ModTree(Event):
    type: Literal["mod_tree"]
    rid: int | None = None
    component: str | None = None
    instance_id: str | None = None
    tree: dict | None = None
    props: dict | None = None
    hooked: bool | None = None
    client_modules: dict | None = None


class ModReply(Event):
    type: Literal["mod_reply"]
    rid: int
    answer: Unknown = None


class ModRequest(Event):
    type: Literal["mod_request"]
    id: str
    kind: str
    text: str | None = None
    mode: str | None = None
    plugin: str | None = None
    agent_id: str | None = None


class ModFocus(Event):
    type: Literal["mod_focus"]
    component: str | None = None
    instance_id: str | None = None
    plugin: str | None = None
    key: str | None = None


class ModScroll(Event):
    type: Literal["mod_scroll"]
    component: str | None = None
    instance_id: str | None = None
    offset: int = 0
    follow_end: bool | None = None


class SessionMessage(Event):
    type: Literal["session_message"]
    name: str | None = None
    text: str
    chat: str | None = None


class PluginMessage(Event):
    type: Literal["plugin_message"]
    name: str | None = None
    text: str


class ScheduledMessage(Event):
    type: Literal["scheduled_message"]
    text: str


class AgentReport(Event):
    type: Literal["agent_report"]
    name: str | None = None
    text: str


class Todos(Event):
    type: Literal["todos"]
    items: list[TodoItem]


class Task(Event):
    type: Literal["task"]
    id: str
    content: str | None = None
    status: str | None = None


class SessionStarted(Event):
    type: Literal["session_started"]
    session_id: str | None = None


class Result(Event):
    type: Literal["result"]
    session_id: str | None = None
    cost_usd: float | None = None
    is_error: bool | None = None


class Context(Event):
    type: Literal["context"]
    context_tokens: int | None = None
    context_window: int | None = None
    media_bytes: int | None = None


class CompactLimit(Event):
    type: Literal["compact_limit"]
    model: str
    compact_at: int | None = None
    context_window: int | None = None


class RateLimit(Event):
    type: Literal["rate_limit"]
    windows: list[LimitWindow]


class Cache(Event):
    type: Literal["cache"]
    cache: dict | None = None


class Anchor(Event):
    type: Literal["anchor"]
    uuid: str


class Retract(Event):
    type: Literal["retract"]
    uuids: list[str]
    tools: list[str]


class Done(Event):
    type: Literal["done"]


class Interrupted(Event):
    type: Literal["interrupted"]


class Attached(Event):
    type: Literal["attached"]


class Error(Event):
    type: Literal["error"]
    message: str


class ApiError(Event):
    type: Literal["api_error"]
    text: str
    severity: str | None = None
    resume: Literal["continue", "retry"] | None = None
    uuid: str | None = None
    signed_out: str | None = None


class Queued(Event):
    type: Literal["queued"]
    id: str | None = None
    text: str


class Queue(Event):
    type: Literal["queue"]
    items: list[QueuedItem]
    quick_reply: bool = False


class QuickReply(Event):
    """Claude's short answer to a message waiting behind the running turn; uuid names its row once written."""

    type: Literal["quick_reply"]
    ids: list[str]
    uuid: str | None = None
    text: str


class Dequeued(Event):
    type: Literal["dequeued"]
    ids: list[str | None]
    text: str | None = None
    uuid: str | None = None
    replaced: list[str] = []
    reply: ReplyExcerpt | None = None
    joined_replies: list[ReplyExcerpt | None] = []
    quick_reply: str | None = None
    consumed: int = 0
    dropped: bool = False


class Taken(Event):
    """A queued message the CLI took into a turn, shown before the transcript holds its row."""

    type: Literal["taken"]
    ids: list[str]
    text: str
    replaced: list[str] = []
    reply: ReplyExcerpt | None = None
    joined_replies: list[ReplyExcerpt | None] = []
    quick_reply: str | None = None


class Requeued(Event):
    """A taken message a Stop put back in the CLI's queue: it waits again and runs in a later turn."""

    type: Literal["requeued"]
    ids: list[str]


class ShellOutput(Event):
    type: Literal["shell_output"]
    stream: Literal["stdout", "stderr"]
    text: str


class ShellExit(Event):
    type: Literal["shell_exit"]
    prompt: str


class HistoryChunk(Event):
    type: Literal["history_chunk"]
    session_id: str
    items: list[dict]
    start_index: int
    has_more: bool
    earlier: str | None = None
    earlier_prompts: list[str] = []


class Tail(Event):
    type: Literal["tail"]
    items: list[dict]


class InteractionRequest(Event):
    type: Literal["interaction_request"]
    id: str
    kind: str
    awaiting: Awaiting
    tool_name: str | None = None
    tool_kind: str | None = None
    tool_use_id: str | None = None
    input: str | None = None
    summary: str | None = None
    reason: str | None = None
    options: list[InteractionOption] = []
    free_text: Unknown = None
    title: str | None = None
    title_key: str | None = None
    icon: str | None = None
    blocks: list[dict] = []
    submit: str | None = None
    submit_key: str | None = None
    dismiss: dict | None = None
    present: str | None = None
    variant: str | None = None
    mod: dict | None = None
    block_id: str | None = None


class InteractionResolved(Event):
    type: Literal["interaction_resolved"]
    id: str
    option_id: str | None = None
    values: Unknown = None
    dismissed: bool | None = None


class Pong(Event):
    type: Literal["pong"]



ChatEvent = Annotated[
    Ready | PermissionMode | Generation | Rejected | Activity | AgentState | History | Stop | TerminalOpened | AssistantText | Media | Thinking | Working | ToolUse | Workflow | Calls | Scheduled | ToolResult | FileChange | Shared | Compacting | CompactingEnded | Status | Compact | CompactSummary | AskText | AskWorking | AskSession | Command | Usage | SessionInfo | Component | Reloaded | Agent | Program | TaskRunning | TaskProgress | AgentResult | ThinkingTokens | ThinkingTime | Hook | Notification | Notice | Mods | Commands | ModToast | ModNotify | ModNotifyCancel | ModInvalidate | ModTree | ModReply | ModRequest | ModFocus | ModScroll | SessionMessage | PluginMessage | ScheduledMessage | AgentReport | Todos | Task | SessionStarted | Result | Context | CompactLimit | RateLimit | Cache | Anchor | Retract | Done | Interrupted | Attached | Error | ApiError | Queued | Queue | QuickReply | Dequeued | Taken | Requeued | ShellOutput | ShellExit | HistoryChunk | Tail | InteractionRequest | InteractionResolved | Pong,
    Field(discriminator="type"),
]

CHAT_EVENT = TypeAdapter(ChatEvent)
