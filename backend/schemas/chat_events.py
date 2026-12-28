"""Outbound WebSocket events of the chat channel, the contract the app's types are generated from."""

from typing import Annotated, Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, WithJsonSchema

Unknown = Annotated[Any, WithJsonSchema({"tsType": "unknown"})]

Awaiting = Literal["permission", "question", "component"]


class Shape(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Event(Shape):
    seq: Optional[int] = None
    ts: Optional[int] = None
    channel: Optional[str] = None
    parent: Optional[str] = None
    before: Optional[str] = None
    replay: Optional[bool] = None


class QueuedItem(Shape):
    id: Optional[str] = None
    text: str = ""
    attachments: list[str] = []
    ts: Optional[int] = None
    cli_uuid: Optional[str] = None
    taken: Optional[bool] = None
    withdrawn: Optional[bool] = None
    quick_reply: Optional[str] = None


class ReplyExcerpt(Shape):
    role: str
    text: str
    ts: Optional[int] = None


class DiffLine(Shape):
    kind: str
    text: str


class SharedFile(Shape):
    name: str
    url: str


class QueryCall(Shape):
    connection: str
    name: str
    database: Optional[str] = None
    schema_name: Optional[str] = Field(default=None, alias="schema")
    sql: str
    writes: bool
    saved: bool


class QueryColumn(Shape):
    name: str
    type: str
    primary_key: bool
    nullable: bool
    auto: bool
    default: Optional[str] = None


class QueryEffect(Shape):
    action: Literal["inserted", "updated", "deleted", "created", "altered", "dropped"]
    object: str
    schema_name: Optional[str] = Field(default=None, alias="schema")
    name: str


class QueryColumnChange(Shape):
    change: Literal["added", "removed", "changed"]
    name: str
    type: str
    nullable: bool
    default: Optional[str] = None
    was_type: Optional[str] = None


class QueryStatement(Shape):
    kind: Literal["rows", "changed", "structure", "done"]
    columns: Optional[list[str]] = None
    rows: Optional[list[list[Optional[str]]]] = None
    affected: Optional[int] = None
    more: bool = False
    structure: Optional[list[QueryColumn]] = None
    changes: Optional[list[QueryColumnChange]] = None
    effect: Optional[QueryEffect] = None


class Finding(Shape):
    file: Optional[str] = None
    line: Optional[int] = None
    summary: Optional[str] = None
    failure_scenario: Optional[str] = None
    severity: Optional[str] = None
    verdict: Optional[str] = None
    outcome: Optional[str] = None


class SentMessage(Shape):
    to: Optional[str] = None
    agent: bool
    new: bool
    server: Optional[str] = None
    text: str
    files: list[str]


class WorkflowPhase(Shape):
    index: int
    title: str


class WorkflowAgent(Shape):
    index: int
    label: str
    phase: Optional[int] = None
    state: Literal["waiting", "running", "done", "failed"]
    model: Optional[str] = None
    tokens: Optional[int] = None
    duration_ms: Optional[int] = None
    step: Optional[str] = None
    prompt: Optional[str] = None
    result: Optional[str] = None


class WorkflowRun(Shape):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    duration_ms: Optional[int] = None
    phases: list[WorkflowPhase]
    agents: list[WorkflowAgent]


class TodoItem(Shape):
    content: str
    status: str
    active_form: Optional[str] = None


class LimitWindow(Shape):
    id: str
    percent: float
    resets_at: Optional[int] = None
    severity: Optional[str] = None


class StatusLine(Shape):
    plugin: str
    text: Optional[str] = None


class ResultMedia(Shape):
    ref: str
    kind: Literal["image", "pdf"]


class PlacedRow(Shape):
    plugin: str
    id: str
    request_id: str
    after_uuid: Optional[str] = None


class InteractionOption(Shape):
    id: str
    label: Optional[str] = None
    description: Optional[str] = None
    preview: Optional[str] = None
    kind: Optional[str] = None
    quick: bool = False


class AgentAccount(Shape):
    provider: bool


class Ready(Event):
    type: Literal["ready"]
    session_id: Optional[str] = None
    project: Optional[str] = None
    cwd: Optional[str] = None
    account: Optional[str] = None
    model: Optional[str] = None
    effort: Optional[str] = None
    ultracode: Optional[bool] = None
    permission_mode: Optional[str] = None
    media: Optional[str] = None
    media_options: Optional[dict[str, str]] = None
    running: bool
    activity: Optional[str] = None
    resident: bool
    resumed: bool
    stale: bool = False
    committed_count: Optional[int] = None
    queued: list[QueuedItem]
    quick_reply: bool = False
    agent: Optional[str] = None
    unlocked: bool = False


class PermissionMode(Event):
    type: Literal["permission_mode"]
    mode: str


class Generation(Event):
    type: Literal["generation"]
    account: Optional[str] = None
    model: Optional[str] = None
    effort: Optional[str] = None
    ultracode: Optional[bool] = None
    permission_mode: Optional[str] = None
    media: Optional[str] = None
    media_options: Optional[dict[str, str]] = None


class Rejected(Event):
    type: Literal["rejected"]
    request: Optional[str] = None
    id: Optional[str] = None
    message: str


class RequestOption(Shape):
    id: str
    label: Optional[str] = None


class PermissionRequest(Shape):
    id: str
    summary: str
    options: list[RequestOption]


class Activity(Event):
    type: Literal["activity"]
    state: str
    resident: bool
    awaiting: Optional[Awaiting] = None
    request: Optional[PermissionRequest] = None
    account: Optional[str] = None


class AgentState(Event):
    type: Literal["agent_state"]
    agent: Optional[str] = None
    status: Optional[str] = None
    reason: Optional[str] = None
    detail: Optional[str] = None
    session_id: Optional[str] = None
    title: Optional[str] = None
    options: Optional[list[dict]] = None
    commands: Optional[list[dict]] = None
    usage: Optional[dict] = None
    methods: Optional[list[dict]] = None
    signing_in: Unknown = None
    login_url: Optional[str] = None
    prompt: Unknown = None
    sessions: Optional[dict] = None
    logout: Optional[bool] = None
    info: Optional[dict] = None
    accounts: Optional[list[dict]] = None


class History(Event):
    type: Literal["history"]
    items: list[dict]
    start_index: int = 0
    has_more: bool = False


class Stop(Event):
    type: Literal["stop"]
    reason: Optional[str] = None
    severity: Optional[str] = None


class TerminalOpened(Event):
    type: Literal["terminal_opened"]
    id: str
    title: Optional[str] = None
    cwd: Optional[str] = None
    shell: Optional[str] = None
    pty: Unknown = None
    cols: Optional[int] = None
    rows: Optional[int] = None
    alive: Optional[bool] = None
    busy: Optional[bool] = None
    exit_status: Optional[int] = None
    created_at: Optional[float] = None


class AssistantText(Event):
    type: Literal["assistant_text"]
    text: str


class Thinking(Event):
    type: Literal["thinking"]
    text: Optional[str] = None
    more: Optional[bool] = None
    label: Optional[bool] = None


class Working(Event):
    type: Literal["working"]
    id: Optional[str] = None
    tool: Optional[str] = None
    input: Optional[str] = None
    thinking: Optional[bool] = None


class ToolUse(Event):
    type: Literal["tool_use"]
    id: Optional[str] = None
    name: Optional[str] = None
    mcp: Optional[bool] = None
    standalone: bool = False
    input: Optional[str] = None
    result: Optional[str] = None
    result_media: Optional[list[ResultMedia]] = None
    ms: Optional[int] = None
    query: Optional[QueryCall] = None
    statements: Optional[list[QueryStatement]] = None
    findings: Optional[list[Finding]] = None
    sent: Optional[SentMessage] = None
    chat: Optional[str] = None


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
    at: Optional[int] = None
    repeats: bool
    paced: bool


class Scheduled(Event):
    """The prompts the chat's CLI keeps for later, whole each time."""
    type: Literal["scheduled"]
    items: list[ScheduledPrompt]


class ToolResult(Event):
    type: Literal["tool_result"]
    tool_use_id: Optional[str] = None
    content: Optional[str] = None
    media: Optional[list[ResultMedia]] = None
    ms: Optional[int] = None
    is_error: Optional[bool] = None
    blocked_by: Optional[str] = None
    stopped: Optional[Literal["interrupted", "denied"]] = None
    statements: Optional[list[QueryStatement]] = None
    chat: Optional[str] = None
    to: Optional[str] = None


class FileChange(Event):
    type: Literal["file_change"]
    id: Optional[str] = None
    name: Optional[str] = None
    path: str
    diff_lines: list[DiffLine] = []
    label: Optional[bool] = None
    cell_id: Optional[str] = None
    edit_mode: Optional[str] = None


class Shared(Event):
    type: Literal["shared"]
    id: Optional[str] = None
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
    cost: Optional[float] = None


class Compacting(Event):
    type: Literal["compacting"]


class CompactingEnded(Event):
    type: Literal["compacting_ended"]


class Status(Event):
    """What the turn is held by; resting says whether a message sent while waiting is taken at once."""

    type: Literal["status"]
    kind: str
    resting: Optional[bool] = None
    attempt: Optional[int] = None
    max_retries: Optional[int] = None
    retry_delay_ms: Optional[float] = None
    error_status: Optional[int] = None
    error: Optional[str] = None
    no_response: Unknown = None
    resets_at: Optional[float] = None


class Compact(Event):
    type: Literal["compact"]
    earlier: Optional[str] = None
    trigger: Optional[str] = None
    pre_tokens: Optional[int] = None
    post_tokens: Optional[int] = None
    summary: Optional[str] = None


class CompactSummary(Event):
    type: Literal["compact_summary"]
    earlier: Optional[str] = None
    trigger: Optional[str] = None
    pre_tokens: Optional[int] = None
    post_tokens: Optional[int] = None
    summary: Optional[str] = None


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
    local: Optional[bool] = None


class Usage(Event):
    type: Literal["usage"]
    plan: Optional[str] = None
    windows: Optional[list[dict]] = None
    error: Optional[str] = None
    reason: Optional[str] = None
    retry_at: Optional[int] = None
    local: Optional[bool] = None


class SessionInfo(Event):
    type: Literal["session_info"]
    session_id: Optional[str] = None
    cwd: Optional[str] = None
    account: Optional[str] = None
    email: Optional[str] = None
    plan: Optional[str] = None
    model: Optional[str] = None
    effort: Optional[str] = None
    ultracode: Optional[bool] = None
    permission_mode: Optional[str] = None


class Component(Event):
    type: Literal["component"]
    block_id: Optional[str] = None
    title: Optional[str] = None
    title_key: Optional[str] = None
    icon: Optional[str] = None
    blocks: list[dict]
    local: Optional[bool] = None


class Reloaded(Event):
    type: Literal["reloaded"]
    command: str
    resident: bool
    failed: Optional[bool] = None
    plugins: Optional[int] = None
    commands: Optional[int] = None
    agents: Optional[int] = None
    mcp_servers: Optional[int] = None
    errors: Optional[int] = None
    held: Optional[bool] = None
    pending: Optional[bool] = None


class Agent(Event):
    type: Literal["agent"]
    id: Optional[str] = None
    subagent_type: Optional[str] = None
    description: Optional[str] = None
    model: Optional[str] = None
    effort: Optional[str] = None
    agent: Optional[str] = None
    account: Optional[AgentAccount] = None


class Program(Event):
    type: Literal["program"]
    id: str
    name: str
    description: Optional[str] = None


class TaskRunning(Event):
    type: Literal["task_running"]
    id: Optional[str] = None
    task: Optional[str] = None
    agent: bool = False
    description: Optional[str] = None
    tokens: Optional[int] = None
    tool_uses: Optional[int] = None
    duration_ms: Optional[int] = None


class TaskProgress(Event):
    type: Literal["task_progress"]
    id: Optional[str] = None
    tokens: Optional[int] = None
    tool_uses: Optional[int] = None
    duration_ms: Optional[int] = None


class AgentResult(Event):
    type: Literal["agent_result"]
    id: Optional[str] = None
    status: Optional[str] = None
    duration_ms: Optional[int] = None
    tokens: Optional[int] = None
    tool_uses: Optional[int] = None


class ThinkingTokens(Event):
    type: Literal["thinking_tokens"]
    tokens: int
    final: Optional[bool] = None


class ThinkingTime(Event):
    type: Literal["thinking_time"]
    ms: int


class Hook(Event):
    type: Literal["hook"]
    event: Optional[str] = None
    matcher: Optional[str] = None
    text: str
    level: Optional[Literal["warning"]] = None
    raw: bool = False


class Notification(Event):
    type: Literal["notification"]
    text: str
    result: Optional[str] = None


class Notice(Event):
    type: Literal["notice"]
    name: Optional[str] = None
    text: str
    key: Optional[Literal["disk_full"]] = None
    level: Optional[str] = None
    uuid: Optional[str] = None
    mod_row: Optional[str] = None


class Mods(Event):
    type: Literal["mods"]
    surface: bool
    panes: list[dict]
    shown_id: Optional[str] = None
    focused_id: Optional[str] = None
    focus_requested_id: Optional[str] = None
    status: list[StatusLine]
    commands: list[dict]
    placed: list[PlacedRow] = []


class Commands(Event):
    type: Literal["commands"]
    commands: list[dict]


class ModToast(Event):
    type: Literal["mod_toast"]
    plugin: Optional[str] = None
    text: str
    timeout_ms: Optional[int] = None


class ModNotify(Event):
    type: Literal["mod_notify"]
    plugin: Optional[str] = None
    source: str
    title: Optional[str] = None
    text: str
    key: Optional[str] = None
    delay_ms: Optional[int] = None
    at: Optional[int] = None
    until_back: bool = False


class ModNotifyCancel(Event):
    type: Literal["mod_notify_cancel"]
    source: str
    key: Optional[str] = None


class ModInvalidate(Event):
    type: Literal["mod_invalidate"]
    instances: Optional[list[dict]] = None


class ModTree(Event):
    type: Literal["mod_tree"]
    rid: Optional[int] = None
    component: Optional[str] = None
    instance_id: Optional[str] = None
    tree: Optional[dict] = None
    props: Optional[dict] = None
    hooked: Optional[bool] = None
    client_modules: Optional[dict] = None


class ModReply(Event):
    type: Literal["mod_reply"]
    rid: int
    answer: Unknown = None


class ModRequest(Event):
    type: Literal["mod_request"]
    id: str
    kind: str
    text: Optional[str] = None
    mode: Optional[str] = None
    plugin: Optional[str] = None
    agent_id: Optional[str] = None


class ModFocus(Event):
    type: Literal["mod_focus"]
    component: Optional[str] = None
    instance_id: Optional[str] = None
    plugin: Optional[str] = None
    key: Optional[str] = None


class ModScroll(Event):
    type: Literal["mod_scroll"]
    component: Optional[str] = None
    instance_id: Optional[str] = None
    offset: int = 0
    follow_end: Optional[bool] = None


class SessionMessage(Event):
    type: Literal["session_message"]
    name: Optional[str] = None
    text: str
    chat: Optional[str] = None


class PluginMessage(Event):
    type: Literal["plugin_message"]
    name: Optional[str] = None
    text: str


class ScheduledMessage(Event):
    type: Literal["scheduled_message"]
    text: str


class AgentReport(Event):
    type: Literal["agent_report"]
    name: Optional[str] = None
    text: str


class Todos(Event):
    type: Literal["todos"]
    items: list[TodoItem]


class Task(Event):
    type: Literal["task"]
    id: str
    content: Optional[str] = None
    status: Optional[str] = None


class SessionStarted(Event):
    type: Literal["session_started"]
    session_id: Optional[str] = None


class Result(Event):
    type: Literal["result"]
    session_id: Optional[str] = None
    cost_usd: Optional[float] = None
    is_error: Optional[bool] = None


class Context(Event):
    type: Literal["context"]
    context_tokens: Optional[int] = None
    context_window: Optional[int] = None
    media_bytes: Optional[int] = None


class CompactLimit(Event):
    type: Literal["compact_limit"]
    model: str
    compact_at: Optional[int] = None
    context_window: Optional[int] = None


class RateLimit(Event):
    type: Literal["rate_limit"]
    windows: list[LimitWindow]


class Cache(Event):
    type: Literal["cache"]
    cache: Optional[dict] = None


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
    severity: Optional[str] = None
    resume: Optional[Literal["continue", "retry"]] = None
    uuid: Optional[str] = None
    signed_out: Optional[str] = None


class Queued(Event):
    type: Literal["queued"]
    id: Optional[str] = None
    text: str


class Queue(Event):
    type: Literal["queue"]
    items: list[QueuedItem]
    quick_reply: bool = False


class QuickReply(Event):
    """Claude's short answer to a message waiting behind the running turn; uuid names its row once written."""

    type: Literal["quick_reply"]
    ids: list[str]
    uuid: Optional[str] = None
    text: str


class Dequeued(Event):
    type: Literal["dequeued"]
    ids: list[Optional[str]]
    text: Optional[str] = None
    uuid: Optional[str] = None
    reply: Optional[ReplyExcerpt] = None
    joined_replies: list[Optional[ReplyExcerpt]] = []
    quick_reply: Optional[str] = None
    consumed: int = 0
    dropped: bool = False


class Taken(Event):
    """A queued message the CLI took into a turn, shown before the transcript holds its row."""

    type: Literal["taken"]
    ids: list[str]
    text: str
    reply: Optional[ReplyExcerpt] = None
    joined_replies: list[Optional[ReplyExcerpt]] = []
    quick_reply: Optional[str] = None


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
    earlier: Optional[str] = None
    earlier_prompts: list[str] = []


class Tail(Event):
    type: Literal["tail"]
    items: list[dict]


class InteractionRequest(Event):
    type: Literal["interaction_request"]
    id: str
    kind: str
    awaiting: Awaiting
    tool_name: Optional[str] = None
    tool_kind: Optional[str] = None
    tool_use_id: Optional[str] = None
    input: Optional[str] = None
    summary: Optional[str] = None
    reason: Optional[str] = None
    options: list[InteractionOption] = []
    free_text: Unknown = None
    title: Optional[str] = None
    title_key: Optional[str] = None
    icon: Optional[str] = None
    blocks: list[dict] = []
    submit: Optional[str] = None
    submit_key: Optional[str] = None
    dismiss: Optional[dict] = None
    present: Optional[str] = None
    variant: Optional[str] = None
    mod: Optional[dict] = None
    block_id: Optional[str] = None


class InteractionResolved(Event):
    type: Literal["interaction_resolved"]
    id: str
    option_id: Optional[str] = None
    values: Unknown = None
    dismissed: Optional[bool] = None


class Pong(Event):
    type: Literal["pong"]



ChatEvent = Annotated[
    Union[
        Ready, PermissionMode, Generation, Rejected, Activity, AgentState, History, Stop, TerminalOpened,
        AssistantText, Media, Thinking, Working, ToolUse, Workflow, Calls, Scheduled, ToolResult, FileChange, Shared, Compacting, CompactingEnded,
        Status, Compact, CompactSummary, AskText, AskWorking, AskSession, Command, Usage, SessionInfo, Component,
        Reloaded, Agent, Program, TaskRunning, TaskProgress, AgentResult, ThinkingTokens, ThinkingTime, Hook, Notification, Notice, Mods, Commands,
        ModToast, ModNotify, ModNotifyCancel, ModInvalidate, ModTree, ModReply, ModRequest, ModFocus, ModScroll, SessionMessage,
        PluginMessage, ScheduledMessage, AgentReport, Todos, Task, SessionStarted, Result, Context, CompactLimit, RateLimit, Cache, Anchor, Retract,
        Done, Interrupted, Attached, Error, ApiError, Queued, Queue, QuickReply, Dequeued, Taken, Requeued, ShellOutput, ShellExit, HistoryChunk, Tail,
        InteractionRequest, InteractionResolved, Pong,
    ],
    Field(discriminator="type"),
]

CHAT_EVENT = TypeAdapter(ChatEvent)
