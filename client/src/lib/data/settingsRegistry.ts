export type SettingKind = "boolean" | "number" | "string" | "strings" | "json";

export interface ClientSetting {
  key: string;
  kind: SettingKind;
  fallback: string | number | boolean | object;
  backup: boolean;
  legacy?: string;
  perWindow?: boolean;
}

export const CLIENT_SETTINGS: ClientSetting[] = [
  { key: "notify_task_done", kind: "boolean", fallback: false, backup: true },
  { key: "notify_interaction", kind: "boolean", fallback: true, backup: true },
  { key: "notify_claude", kind: "boolean", fallback: true, backup: true },
  { key: "notify_mods", kind: "boolean", fallback: true, backup: true },
  { key: "notify_battery", kind: "boolean", fallback: true, backup: true },
  { key: "notify_unplugged", kind: "boolean", fallback: false, backup: true },
  { key: "battery_border", kind: "boolean", fallback: true, backup: true },
  { key: "battery_indicator", kind: "boolean", fallback: true, backup: true },
  { key: "markdown_preview_formatted", kind: "boolean", fallback: true, backup: true },
  { key: "code_line_numbers", kind: "boolean", fallback: true, backup: true },
  { key: "project_diff", kind: "boolean", fallback: false, backup: true },
  { key: "project_changed_only", kind: "boolean", fallback: false, backup: true },
  { key: "project_commit_open", kind: "boolean", fallback: false, backup: true },
  { key: "project_commit_height", kind: "number", fallback: 40, backup: true },
  { key: "open_files", kind: "string", fallback: "full", backup: true },
  { key: "chat_full_width", kind: "boolean", fallback: true, backup: true },
  { key: "chat_open_mode", kind: "string", fallback: "interface", backup: true },
  { key: "chat_terminal_screen", kind: "string", fallback: "fullscreen", backup: true },
  { key: "background_veil", kind: "boolean", fallback: true, backup: true },
  { key: "show_timestamps", kind: "boolean", fallback: true, backup: true },
  { key: "show_scroll_date", kind: "boolean", fallback: false, backup: true },
  { key: "show_elapsed_time", kind: "boolean", fallback: false, backup: true },
  { key: "show_last_used", kind: "boolean", fallback: false, backup: true },
  { key: "show_script_actions", kind: "boolean", fallback: true, backup: true },
  { key: "confirm_external_links", kind: "boolean", fallback: true, backup: true },
  { key: "speech_auto_read", kind: "string", fallback: "off", backup: true },
  { key: "speech_voice", kind: "string", fallback: "", backup: true },
  { key: "speech_rate", kind: "number", fallback: 1, backup: true },
  { key: "media_volume", kind: "number", fallback: 1, backup: false },
  { key: "media_muted", kind: "boolean", fallback: false, backup: false },
  { key: "mod_band_handle", kind: "boolean", fallback: true, backup: true },
  { key: "pane_bar", kind: "strings", fallback: "", backup: true },
  { key: "pane_menu", kind: "strings", fallback: "", backup: true },
  { key: "minimize_to_tray", kind: "boolean", fallback: false, backup: true },
  { key: "companion_bar_side", kind: "string", fallback: "right", backup: true },
  { key: "companion_scrollbars", kind: "boolean", fallback: false, backup: true },
  { key: "companion_keep_alive", kind: "boolean", fallback: false, backup: true },
  { key: "browser_adblock", kind: "boolean", fallback: true, backup: true },
  { key: "browser_adblock_lists", kind: "strings", fallback: "easylist,easyprivacy,ublock", backup: true },
  { key: "browser_adblock_allowed", kind: "strings", fallback: "", backup: true },
  { key: "browser_proxy", kind: "string", fallback: "system", backup: true },
  { key: "browser_proxy_url", kind: "string", fallback: "", backup: true },
  { key: "browser_proxy_bypass", kind: "string", fallback: "", backup: true },
  { key: "browser_viewport", kind: "string", fallback: "", backup: true, legacy: "browser.preset" },
  { key: "browser_zoom", kind: "json", fallback: {}, backup: false, legacy: "browser.zoom" },
  { key: "page_zoom", kind: "number", fallback: 1, backup: false },
  { key: "browser_favorites", kind: "json", fallback: [], backup: true },
  { key: "mod_band_hidden", kind: "boolean", fallback: false, backup: true, legacy: "mods.bandHidden" },
  { key: "discord_presence", kind: "boolean", fallback: false, backup: true },
  { key: "discord_status", kind: "boolean", fallback: true, backup: true },
  { key: "discord_time", kind: "boolean", fallback: true, backup: true },
  { key: "discord_model", kind: "boolean", fallback: true, backup: true },
  { key: "discord_environment", kind: "boolean", fallback: false, backup: true },
  { key: "discord_project", kind: "boolean", fallback: false, backup: true },
  { key: "discord_chat_title", kind: "boolean", fallback: false, backup: true },
  { key: "discord_hide_idle", kind: "boolean", fallback: false, backup: true },
  { key: "environment_locked", kind: "boolean", fallback: false, backup: true },
  { key: "collapsed_categories", kind: "strings", fallback: "", backup: true },
  { key: "hidden_categories", kind: "strings", fallback: "", backup: true },
  { key: "hidden_projects", kind: "strings", fallback: "", backup: true },
  { key: "pane_sections", kind: "strings", fallback: "", backup: true },
  { key: "shared_sort_field", kind: "string", fallback: "date", backup: true },
  { key: "shared_sort_ascending", kind: "boolean", fallback: false, backup: true },
  { key: "shared_hidden_kinds", kind: "strings", fallback: "", backup: true },
  { key: "shared_show_hidden", kind: "boolean", fallback: false, backup: true },
  { key: "local_server_enabled", kind: "boolean", fallback: false, backup: true },
  { key: "local_server_dir", kind: "string", fallback: "", backup: true },
  { key: "local_server_source", kind: "string", fallback: "", backup: true },
  { key: "local_server_command_path", kind: "string", fallback: "", backup: true },
  { key: "local_server_python", kind: "string", fallback: "auto", backup: true },
  { key: "local_server_python_path", kind: "string", fallback: "", backup: true },
  { key: "local_server_mode", kind: "string", fallback: "local", backup: true },
  { key: "local_server_public_host", kind: "string", fallback: "", backup: true },
  { key: "left_width", kind: "number", fallback: 280, backup: true },
  { key: "right_width", kind: "number", fallback: 380, backup: true },
  { key: "left_expanded", kind: "boolean", fallback: true, backup: false },
  { key: "tabs_state", kind: "string", fallback: "", backup: false },
  { key: "tabs_active", kind: "string", fallback: "", backup: false, perWindow: true },
  { key: "right_pane", kind: "string", fallback: "", backup: false, perWindow: true },
  { key: "agent_pane", kind: "string", fallback: "", backup: false },
  { key: "agent_active", kind: "json", fallback: {}, backup: false, perWindow: true },
  { key: "agent_last", kind: "string", fallback: "", backup: false },
  { key: "agent_folders", kind: "json", fallback: {}, backup: false },
  { key: "visibility_simple", kind: "string", fallback: "", backup: false },
  { key: "visibility_steps", kind: "string", fallback: "", backup: false },
  { key: "visibility_tokens", kind: "string", fallback: "", backup: false },
  { key: "visibility_timings", kind: "string", fallback: "", backup: false },
  { key: "visibility_thinking", kind: "string", fallback: "", backup: false },
  { key: "visibility_tool_use", kind: "string", fallback: "", backup: false },
  { key: "visibility_file_change", kind: "string", fallback: "", backup: false },
  { key: "visibility_hooks", kind: "string", fallback: "", backup: false },
  { key: "visibility_notices", kind: "string", fallback: "", backup: false },
  { key: "visibility_compact", kind: "string", fallback: "", backup: false },
  { key: "skipped_release", kind: "string", fallback: "", backup: false },
];

export const BACKED_UP = CLIENT_SETTINGS.filter((setting) => setting.backup);

export const CLIENT_DEFAULTS = Object.fromEntries(
  CLIENT_SETTINGS.map((setting) => [setting.key, setting.fallback]),
);

export const PER_WINDOW_KEYS = new Set(CLIENT_SETTINGS.filter((setting) => setting.perWindow).map((setting) => setting.key));

export const LEGACY_KEYS = new Map(
  CLIENT_SETTINGS.flatMap((setting) => (setting.legacy ? [[setting.key, setting.legacy] as const] : [])),
);
