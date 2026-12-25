"""Inbound WebSocket message models for the chat channel."""

from typing import Annotated, Any, Literal, Optional, Union

from pydantic import AfterValidator, BaseModel, Field, TypeAdapter


def _clamped(low: int, high: int) -> AfterValidator:
    return AfterValidator(lambda value: min(max(value, low), high))


class VisibilityPrefs(BaseModel):
    simple: Optional[bool] = None
    tokens: Optional[bool] = None
    timings: Optional[bool] = None
    thinking: Optional[str] = None
    tool_use: Optional[str] = None
    file_change: Optional[str] = None
    hooks: Optional[str] = None
    notices: Optional[str] = None
    compact: Optional[str] = None


class SetVisibilityMessage(VisibilityPrefs):
    type: Literal["set_visibility"]


class StartMessage(BaseModel):
    type: Literal["start"]
    visibility: Optional[VisibilityPrefs] = None
    cwd: str
    permission_mode: Optional[str] = None
    resume: Optional[str] = None
    fork: bool = False
    model: Optional[str] = None
    account: Optional[str] = None
    effort: Optional[str] = None
    ultracode: Optional[bool] = None
    partial: Optional[bool] = None
    channel: Optional[str] = None
    last_seq: int = 0
    capabilities: list[str] = []
    security_key: Optional[str] = None
    agent: Optional[str] = None
    terminal: bool = False
    shown: bool = True
    locale: Optional[str] = None
    locked_project: Optional[str] = None
    side_channel: Optional[str] = None
    side_resume: Optional[str] = None
    side_last_seq: int = 0
    media: Optional[str] = None
    media_options: dict[str, str] = {}


class PromptMessage(BaseModel):
    type: Literal["prompt"]
    text: str
    attachments: list[str] = []
    id: Optional[str] = None
    channel: Optional[str] = None
    security_key: Optional[str] = None
    locked_project: Optional[str] = None


class SetGenerationMessage(BaseModel):
    type: Literal["set_generation"]
    cwd: Optional[str] = None
    model: Optional[str] = None
    effort: Optional[str] = None
    ultracode: Optional[bool] = None
    partial: Optional[bool] = None
    account: Optional[str] = None
    media: Optional[str] = None
    media_options: Optional[dict[str, str]] = None


class SetPermissionMessage(BaseModel):
    type: Literal["set_permission_mode"]
    mode: str
    security_key: Optional[str] = None


class InterruptMessage(BaseModel):
    type: Literal["interrupt"]
    lane: Optional[str] = None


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
    command: Optional[str] = None


class SideExchange(BaseModel):
    question: str
    response: str


class AskMessage(BaseModel):
    type: Literal["ask"]
    text: str = ""
    resume: Optional[str] = None
    history: list[SideExchange] = []


class InteractionResponseMessage(BaseModel):
    type: Literal["interaction_response"]
    id: str
    option_id: Optional[str] = None
    free_text: Optional[str] = None
    values: Any = None
    chat: Any = None
    dismissed_by: Optional[str] = None


class LoadHistoryMessage(BaseModel):
    type: Literal["load_history"]
    session_id: str
    project: Optional[str] = None
    limit: int = Field(200, ge=1, le=500)
    before_index: Optional[int] = None
    until: Optional[str] = None


class SignalMessage(BaseModel):
    type: Literal["ping", "usage", "session_info", "history", "close_resident", "agent_login_cancel", "agent_logout", "agent_retry"]


class SetOptionMessage(BaseModel):
    type: Literal["set_option"]
    id: str = Field(max_length=256)
    value: Union[bool, str]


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
    kind: Optional[Literal["change", "submit"]] = None
    value: Optional[str] = Field(None, max_length=16384)


class ModElement(BaseModel):
    plugin: str
    key: str


class ModKeyed(ModElement):
    top: int = Field(ge=0)
    bottom: int = Field(ge=0)


class ModStroke(BaseModel):
    key: str = Field(min_length=1, max_length=32)
    ctrl: Optional[Literal[True]] = None
    shift: Optional[Literal[True]] = None
    meta: Optional[Literal[True]] = None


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
    rid: Optional[int] = None
    plugin: Optional[str] = None
    handle: Optional[Union[int, str]] = None
    key: Optional[str] = None
    href: Optional[str] = Field(None, max_length=2048)
    kind: Optional[Literal["change", "submit"]] = None
    value: Optional[str] = None
    id: Optional[str] = None
    component: Optional[ModComponent] = None
    instance_id: Optional[str] = None
    client: Optional[str] = Field(None, max_length=256)
    module: Optional[str] = Field(None, max_length=256)
    event: Optional[ModClientEvent] = None
    data: Optional[Any] = None
    phase: Optional[Literal["load", "render", "run"]] = None
    reason: Optional[str] = Field(None, max_length=200)
    is_held: Optional[bool] = None
    element: Optional[Union[ModElement, str]] = None
    by: Optional[Union[int, Literal["person", "auto", "app"]]] = None
    offset: Optional[int] = Field(None, ge=0)
    body_rows: Optional[int] = Field(None, ge=0)
    content_rows: Optional[int] = Field(None, ge=0)
    keyed: Optional[list[ModKeyed]] = None
    text: Optional[str] = Field(None, max_length=1_000_000)
    cursor: Optional[int] = Field(None, ge=0)
    stroke: Optional[ModStroke] = None


class ModAnswerMessage(BaseModel):
    type: Literal["mod_answer"]
    id: str
    answer: dict = Field(default_factory=dict)


ChatMessage = TypeAdapter(Annotated[
    Union[
        StartMessage,
        PromptMessage,
        UnqueueMessage,
        SendNowMessage,
        SetGenerationMessage,
        SetPermissionMessage,
        SetOptionMessage,
        ShownMessage,
        AgentLoginMessage,
        ModRenderMessage,
        ModActionMessage,
        ModClientModuleMessage,
        ModAnswerMessage,
        SetVisibilityMessage,
        AskMessage,
        ReloadMessage,
        InterruptMessage,
        StopTaskMessage,
        InteractionResponseMessage,
        LoadHistoryMessage,
        SignalMessage,
    ],
    Field(discriminator="type"),
])
