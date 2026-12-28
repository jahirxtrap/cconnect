"""Inbound WebSocket message models for the chat channel."""

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field, TypeAdapter


def _clamped(low: int, high: int) -> AfterValidator:
    return AfterValidator(lambda value: min(max(value, low), high))


class VisibilityPrefs(BaseModel):
    simple: bool | None = None
    tokens: bool | None = None
    timings: bool | None = None
    thinking: str | None = None
    tool_use: str | None = None
    file_change: str | None = None
    hooks: str | None = None
    notices: str | None = None
    compact: str | None = None


class SetVisibilityMessage(VisibilityPrefs):
    type: Literal["set_visibility"]


class StartMessage(BaseModel):
    type: Literal["start"]
    visibility: VisibilityPrefs | None = None
    cwd: str
    permission_mode: str | None = None
    resume: str | None = None
    fork: bool = False
    model: str | None = None
    account: str | None = None
    effort: str | None = None
    ultracode: bool | None = None
    partial: bool | None = None
    channel: str | None = None
    last_seq: int = 0
    capabilities: list[str] = []
    security_key: str | None = None
    agent: str | None = None
    terminal: bool = False
    shown: bool = True
    locale: str | None = None
    locked_project: str | None = None
    side_channel: str | None = None
    side_resume: str | None = None
    side_last_seq: int = 0
    media: str | None = None
    media_options: dict[str, str] = {}


class PromptMessage(BaseModel):
    type: Literal["prompt"]
    text: str
    attachments: list[str] = []
    id: str | None = None
    channel: str | None = None
    security_key: str | None = None
    locked_project: str | None = None


class SetGenerationMessage(BaseModel):
    type: Literal["set_generation"]
    cwd: str | None = None
    model: str | None = None
    effort: str | None = None
    ultracode: bool | None = None
    partial: bool | None = None
    account: str | None = None
    media: str | None = None
    media_options: dict[str, str] | None = None


class SetPermissionMessage(BaseModel):
    type: Literal["set_permission_mode"]
    mode: str
    security_key: str | None = None


class InterruptMessage(BaseModel):
    type: Literal["interrupt"]
    lane: str | None = None


class UnqueueMessage(BaseModel):
    type: Literal["unqueue"]
    id: str


class SendNowMessage(BaseModel):
    type: Literal["send_now"]
    id: str


class StopTaskMessage(BaseModel):
    type: Literal["stop_task"]
    id: str



class ReloadMessage(BaseModel):
    type: Literal["reload"]
    command: str | None = None


class SideExchange(BaseModel):
    question: str
    response: str


class AskMessage(BaseModel):
    type: Literal["ask"]
    text: str = ""
    resume: str | None = None
    history: list[SideExchange] = []


class InteractionResponseMessage(BaseModel):
    type: Literal["interaction_response"]
    id: str
    option_id: str | None = None
    free_text: str | None = None
    values: Any = None
    chat: Any = None
    dismissed_by: str | None = None


class LoadHistoryMessage(BaseModel):
    type: Literal["load_history"]
    session_id: str
    project: str | None = None
    limit: int = Field(200, ge=1, le=500)
    before_index: int | None = None
    until: str | None = None


class SignalMessage(BaseModel):
    type: Literal["ping", "usage", "session_info", "history", "close_resident", "agent_login_cancel", "agent_logout", "agent_retry"]


class SetOptionMessage(BaseModel):
    type: Literal["set_option"]
    id: str = Field(max_length=256)
    value: bool | str


class ShownMessage(BaseModel):
    type: Literal["shown"]
    shown: bool


class AgentLoginMessage(BaseModel):
    type: Literal["agent_login"]
    method: str = Field(max_length=256)


ModComponent = Literal[
    "Pane",
    "AbovePrompt",
    "SessionMode",
    "PromptHint",
    "Spinner",
    "UserMessage",
    "AssistantMessage",
    "ToolUse",
    "ToolResult",
    "ToolGroup",
    "CommandOutput",
    "AskUserQuestion",
    "Placed",
    "CommandRow",
    "AgentRow",
    "Theme",
]


class ModRenderMessage(BaseModel):
    type: Literal["mod_render"]
    component: ModComponent
    instance_id: str = Field(max_length=256)
    props: dict = Field(default_factory=dict)
    columns: Annotated[int, _clamped(10, 500)] = 80
    rows: Annotated[int, _clamped(1, 200)] = 24
    offset: int = Field(0, ge=0)
    placement: Literal["dock", "full"] = "dock"
    rid: int = 0


class ModClientModuleMessage(BaseModel):
    type: Literal["mod_client_module"]
    plugin: str = Field(max_length=256)
    rid: int = 0


class ModClientEvent(BaseModel):
    type: Literal["press", "input", "select"]
    kind: Literal["change", "submit"] | None = None
    value: str | None = Field(None, max_length=16384)


class ModElement(BaseModel):
    plugin: str
    key: str


class ModKeyed(ModElement):
    top: int = Field(ge=0)
    bottom: int = Field(ge=0)


class ModStroke(BaseModel):
    key: str = Field(min_length=1, max_length=32)
    ctrl: Literal[True] | None = None
    shift: Literal[True] | None = None
    meta: Literal[True] | None = None


class ModActionMessage(BaseModel):
    type: Literal["mod_act"]
    action: Literal[
        "press",
        "input",
        "select",
        "close",
        "show",
        "focus",
        "site_focus",
        "site_scroll",
        "client_press",
        "client_message",
        "client_fault",
        "prompt_edit",
        "prompt_autocomplete",
    ]
    rid: int | None = None
    plugin: str | None = None
    handle: int | str | None = None
    key: str | None = None
    href: str | None = Field(None, max_length=2048)
    kind: Literal["change", "submit"] | None = None
    value: str | None = None
    id: str | None = None
    component: ModComponent | None = None
    instance_id: str | None = None
    client: str | None = Field(None, max_length=256)
    module: str | None = Field(None, max_length=256)
    event: ModClientEvent | None = None
    data: Any | None = None
    phase: Literal["load", "render", "run"] | None = None
    reason: str | None = Field(None, max_length=200)
    is_held: bool | None = None
    element: ModElement | str | None = None
    by: int | Literal["person", "auto", "app"] | None = None
    offset: int | None = Field(None, ge=0)
    body_rows: int | None = Field(None, ge=0)
    content_rows: int | None = Field(None, ge=0)
    keyed: list[ModKeyed] | None = None
    text: str | None = Field(None, max_length=1_000_000)
    cursor: int | None = Field(None, ge=0)
    stroke: ModStroke | None = None


class ModAnswerMessage(BaseModel):
    type: Literal["mod_answer"]
    id: str
    answer: dict = Field(default_factory=dict)


ChatMessage = TypeAdapter(Annotated[
    StartMessage | PromptMessage | UnqueueMessage | SendNowMessage | SetGenerationMessage | SetPermissionMessage | SetOptionMessage | ShownMessage | AgentLoginMessage | ModRenderMessage | ModActionMessage | ModClientModuleMessage | ModAnswerMessage | SetVisibilityMessage | AskMessage | ReloadMessage | InterruptMessage | StopTaskMessage | InteractionResponseMessage | LoadHistoryMessage | SignalMessage,
    Field(discriminator="type"),
])
