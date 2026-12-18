"""The single source of truth for backend-owned settings: which exist, their type, default,
and description. Add a setting here — no DB migration, the KV table is unchanged.

Defaults and descriptions live in code (synced into the DB, never authored there) so they
track app versions; the effective value is always `stored override ?? default here`."""

from dataclasses import dataclass
from typing import Any, Optional

from core.config import DEFAULT_EFFORT, DEFAULT_MODEL, DEFAULT_PERMISSION_MODE


@dataclass(frozen=True)
class SettingDef:
    default: Any
    type: type
    description: str
    allowed: Optional[tuple] = None


_SHOW_MODES = ("full", "label", "off")

SETTINGS: dict[str, SettingDef] = {
    "account": SettingDef(None, str, "Claude account used to run chats"),
    "model": SettingDef(DEFAULT_MODEL, str, "Claude model alias used for chat generation"),
    "effort": SettingDef(DEFAULT_EFFORT, str, "Reasoning effort: low..max"),
    "ultracode": SettingDef(False, bool, "Standing workflow orchestration at any effort, where the account and the model allow it"),
    "permission_mode": SettingDef(DEFAULT_PERMISSION_MODE, str, "Default permission mode for new chat sessions"),
    "streaming": SettingDef(True, bool, "Stream tokens (partial messages) as they are generated"),
    "quick_reply": SettingDef(False, bool, "Answer each message sent while Claude works at once, without stopping the running turn"),
    "mcp_disabled": SettingDef("", str, "Built-in cconnect MCP tools hidden from Claude, by name and comma separated"),
    "cli_source": SettingDef("system", str, "Which Claude CLI the backend drives: system, custom, or bundled", allowed=("system", "custom", "bundled")),
    "cli_custom_path": SettingDef(None, str, "Filesystem path to the CLI when cli_source is custom"),
    "show_thinking": SettingDef("full", str, "How to show thinking blocks: full, label, or off", allowed=_SHOW_MODES),
    "show_tool_use": SettingDef("label", str, "How to show tool calls: full, label, or off", allowed=_SHOW_MODES),
    "show_file_change": SettingDef("full", str, "How to show file diffs: full, label, or off", allowed=_SHOW_MODES),
    "show_hooks": SettingDef("full", str, "How to show what hooks report (their messages, failures and blocks): full, label, or off", allowed=_SHOW_MODES),
    "show_notices": SettingDef("off", str, "How to show notices from Claude Code, mods and agents: full, or off to leave all but errors out", allowed=("full", "off")),
    "show_compact": SettingDef("full", str, "How to show compaction blocks: full summary or just a label", allowed=("full", "label")),
    "show_tokens": SettingDef(False, bool, "Report how many tokens each thinking block and subagent spent"),
    "show_timings": SettingDef(False, bool, "Report how long each tool call and subagent took"),
    "group_steps": SettingDef(True, bool, "Fold reads, searches, commands and tool calls in a row into one block with the thinking between them, as Claude Code does in fullscreen"),
    "simple_mode": SettingDef(False, bool, "Collapse thinking, tools and edits into a single working block, like the quick chat"),
    "chat_order": SettingDef("auto", str, "How chats sort inside their category: by last activity, or as arranged by hand", allowed=("auto", "manual")),
    "trash_enabled": SettingDef(False, bool, "Deleting a chat moves it to a trash it can be restored from, instead of removing it"),
    "temp_days": SettingDef(7, int, "Days an item left in a project's temp shared folder lasts when nobody set when it is deleted", allowed=(1, 7, 15, 30)),
    "terminal_shell": SettingDef(None, str, "Shell executable the terminal spawns; empty uses the platform default"),
    "browser_view": SettingDef(False, bool, "Give Claude a browser in the panel: its own tools plus any CDP client (Playwright, Puppeteer, Selenium), so you see what it does and can take over"),
    "suggestions": SettingDef(True, bool, "The model ends a turn with buttons for the next step, either sent as they are or left written for you to finish"),
    "drawings": SettingDef(False, bool, "The model answers with a drawing when a picture explains better than text: a checklist, a diagram or a sketch"),
    "sdk_auto_update": SettingDef(True, bool, "Install the latest Claude Agent SDK every time the server starts"),
    "persistent_sessions": SettingDef(True, bool, "Keep each open chat's Claude process running: instant answers and commands that keep working in the background"),
    "session_grace": SettingDef(300, int, "Seconds a persistent chat or an ACP agent stays alive after the last device closes it, so a reconnection does not restart it"),
    "session_limit": SettingDef(10, int, "How many persistent chats and ACP agents may hold a live process at once; the oldest idle one is closed past that"),
    "memory_reserve": SettingDef(2048, int, "Megabytes of memory kept free: below it the idle chats let go of their processes, oldest first, and a turn that would start one runs on its own"),
    "mod_surfaces": SettingDef(True, bool, "Show what mods report in every chat, and the panes and band they draw in a persistent one through the CLI's internal UI protocol, which can change between versions; off, only the lines the transcript keeps"),
    "default_category": SettingDef("", str, "Category a new chat is filed into; empty leaves it out of every category"),
    "compact_notice_answered": SettingDef(False, bool, "Whether the notice that Claude Code compacts 1M models near 400K, with no size set, was answered"),
}
