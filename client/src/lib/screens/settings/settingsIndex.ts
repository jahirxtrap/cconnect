import { accountsStore } from "$lib/data/accountsStore.svelte";
import { serverSettings } from "$lib/data/serverSettings.svelte";
import { settings } from "$lib/data/settings.svelte";
import { rankLabel } from "$lib/data/textMatch";
import { t } from "$lib/i18n/index.svelte";
import { isDesktop } from "$lib/platform";
import { desktop } from "$lib/platform/desktop.svelte";
import { layout } from "$lib/platform/layout.svelte";
import { webApp } from "$lib/platform/pwa.svelte";
import { describe, shortcuts, SHORTCUTS } from "$lib/platform/shortcuts.svelte";
import { speech } from "$lib/platform/speech.svelte";
import { address, backend } from "$lib/services/backend.svelte";
import { driveAvailable } from "$lib/services/drive/config";
import { deviceBrowsing } from "$lib/screens/browser/deviceEngine";
import { SETTINGS_SECTIONS, type SettingsSection } from "./sections";
import {
  accountSummary,
  accountValue,
  accentValue,
  agentsValue,
  appearanceValue,
  chatOpenModeValue,
  chatTerminalScreenValue,
  companionBarValue,
  companionKeepable,
  companionSettings,
  companionStyled,
  chatBackgroundValue,
  chatLanguageValue,
  chatsValue,
  claudeAgentsValue,
  commandsValue,
  sessionsValue,
  sharedValue,
  cliSourceValue,
  discordValue,
  cliValue,
  effortValue,
  environmentValue,
  fastModeAvailable,
  fontValue,
  generationValue,
  hasProjects,
  hasProviderAccount,
  hooksValue,
  keyGated,
  localeValue,
  localServerValue,
  marketplacesValue,
  mcpValue,
  memoriesValue,
  modelValue,
  multipleAccounts,
  notificationsValue,
  outputStyleValue,
  packsValue,
  permissionValue,
  pluginsValue,
  sdkValue,
  securityKeyValue,
  serviceStatusValue,
  skillsValue,
  speechValue,
  themeValue,
  toolsValue,
  ultracodeAvailable,
  userPromptValue,
} from "./settingsValues";

export type SettingsDialog =
  | "notifications"
  | "security_key"
  | "environments"
  | "local_server"
  | "user_prompt"
  | "commit_prompt"
  | "project_prompt"
  | "export"
  | "import"
  | "drive"
  | "reset"
  | "appearance"
  | "theme"
  | "language"
  | "font"
  | "packs"
  | "accent"
  | "chat_open_mode"
  | "chat_terminal_screen"
  | "chat_background"
  | "shortcuts"
  | "discord"
  | "companion"
  | "browser"
  | "speech"
  | "generation"
  | "permissions"
  | "sessions"
  | "shared"
  | "visibility"
  | "account"
  | "account_actions"
  | "tools"
  | "agents"
  | "drivers"
  | "chats"
  | "privacy";

export interface SettingsEntry {
  id: string;
  label: string;
  summary?: string;
  value?: () => string;
  available?: () => boolean;
  section: SettingsSection;
  group: string;
  dialog?: SettingsDialog;
}

const SETTINGS_ROWS: SettingsEntry[] = [
  { id: "appearance", label: "APPEARANCE", value: appearanceValue, section: "personalization", group: "SETTINGS_PERSONALIZATION" },
  { id: "theme", label: "THEME", value: themeValue, section: "personalization", group: "SETTINGS_PERSONALIZATION" },
  { id: "language", label: "LANGUAGE", value: localeValue, section: "personalization", group: "SETTINGS_PERSONALIZATION" },
  { id: "accent", label: "ACCENT", value: accentValue, section: "personalization", group: "SETTINGS_PERSONALIZATION" },
  { id: "chat_background", label: "CHAT_BACKGROUND", value: chatBackgroundValue, section: "personalization", group: "SETTINGS_PERSONALIZATION", dialog: "chat_background" },
  { id: "background_veil", label: "BACKGROUND_VEIL", summary: "BACKGROUND_VEIL_SUMMARY", section: "personalization", group: "SETTINGS_PERSONALIZATION", dialog: "chat_background" },
  { id: "font", label: "FONT", value: fontValue, section: "personalization", group: "SETTINGS_PERSONALIZATION", dialog: "font" },
  { id: "packs", label: "PACKS", value: packsValue, section: "personalization", group: "SETTINGS_PERSONALIZATION", dialog: "packs" },
  { id: "shortcuts", label: "SHORTCUTS", summary: "SHORTCUTS_SUMMARY", section: "device", group: "SETTINGS_DEVICE", dialog: "shortcuts" },
  { id: "timestamps", label: "SHOW_TIMESTAMPS", summary: "SHOW_TIMESTAMPS_SUMMARY", section: "interface", group: "SETTINGS_INTERFACE" },
  { id: "scroll_date", label: "SHOW_SCROLL_DATE", summary: "SHOW_SCROLL_DATE_SUMMARY", available: () => settings.showTimestamps, section: "interface", group: "SETTINGS_INTERFACE" },
  { id: "elapsed_time", label: "SHOW_ELAPSED_TIME", summary: "SHOW_ELAPSED_TIME_SUMMARY", section: "interface", group: "SETTINGS_INTERFACE" },
  { id: "last_used", label: "SHOW_LAST_USED", summary: "SHOW_LAST_USED_SUMMARY", section: "interface", group: "SETTINGS_INTERFACE" },
  { id: "line_numbers", label: "LINE_NUMBERS", summary: "LINE_NUMBERS_SUMMARY", section: "interface", group: "FILES" },
  { id: "external_links", label: "CONFIRM_EXTERNAL_LINKS", summary: "CONFIRM_EXTERNAL_LINKS_SUMMARY", section: "interface", group: "SETTINGS_INTERFACE" },
  { id: "mod_band_handle", label: "MOD_BAND_HANDLE", summary: "MOD_BAND_HANDLE_SUMMARY", section: "interface", group: "SETTINGS_INTERFACE" },
  { id: "open_files", label: "OPEN_FILES", summary: "OPEN_FILES_SUMMARY", available: () => !layout.mobile, section: "interface", group: "FILES" },
  { id: "chat_width", label: "CHAT_FULL_WIDTH", summary: "CHAT_FULL_WIDTH_SUMMARY", available: () => !layout.mobile, section: "interface", group: "SETTINGS_INTERFACE" },
  { id: "chat_open_mode", label: "CHAT_OPEN_MODE", value: chatOpenModeValue, section: "interface", group: "SETTINGS_INTERFACE" },
  { id: "chat_terminal_screen", label: "CHAT_TERMINAL_SCREEN", value: chatTerminalScreenValue, available: () => settings.chatOpenMode === "terminal", section: "interface", group: "SETTINGS_INTERFACE" },
  { id: "discord", label: "DISCORD_PRESENCE", value: discordValue, available: () => isDesktop, section: "device", group: "SETTINGS_DEVICE", dialog: "discord" },
  { id: "browser", label: "BROWSER", summary: "BROWSER_SUMMARY", available: () => deviceBrowsing, section: "device", group: "SETTINGS_DEVICE", dialog: "browser" },
  { id: "speech", label: "SPEECH", value: speechValue, available: () => speech.available, section: "device", group: "SETTINGS_DEVICE", dialog: "speech" },

  { id: "notifications", label: "NOTIFICATIONS", value: notificationsValue, section: "device", group: "SETTINGS_DEVICE", dialog: "notifications" },
  { id: "battery", label: "BATTERY_OPTIMIZATION", summary: "BATTERY_OPTIMIZATION_SUMMARY", available: () => !!window.AndroidBackground, section: "device", group: "SETTINGS_DEVICE" },
  { id: "autostart", label: "START_WITH_SYSTEM", summary: "START_WITH_SYSTEM_SUMMARY", available: () => isDesktop, section: "device", group: "SETTINGS_DEVICE" },
  { id: "tray", label: "MINIMIZE_TO_TRAY", summary: "MINIMIZE_TO_TRAY_SUMMARY", available: () => isDesktop, section: "device", group: "SETTINGS_DEVICE" },
  { id: "companion", label: "COMPANION", summary: "COMPANION_SUMMARY", available: companionSettings, section: "device", group: "SETTINGS_DEVICE", dialog: "companion" },
  { id: "companion_bar_side", label: "COMPANION_BAR", value: companionBarValue, available: companionStyled, section: "device", group: "SETTINGS_DEVICE", dialog: "companion" },
  { id: "companion_scrollbars", label: "COMPANION_SCROLLBARS", summary: "COMPANION_SCROLLBARS_DESC", available: companionStyled, section: "device", group: "SETTINGS_DEVICE", dialog: "companion" },
  { id: "companion_keep_alive", label: "COMPANION_KEEP_ALIVE", summary: "COMPANION_KEEP_ALIVE_DESC", available: companionKeepable, section: "device", group: "SETTINGS_DEVICE", dialog: "companion" },
  { id: "notify_interaction", label: "NOTIFY_INTERACTION", summary: "NOTIFY_INTERACTION_SUMMARY", section: "device", group: "SETTINGS_DEVICE", dialog: "notifications" },
  { id: "notify_task_done", label: "NOTIFY_TASK_DONE", summary: "NOTIFY_TASK_DONE_SUMMARY", section: "device", group: "SETTINGS_DEVICE", dialog: "notifications" },
  { id: "notify_claude", label: "NOTIFY_CLAUDE", summary: "NOTIFY_CLAUDE_SUMMARY", section: "device", group: "SETTINGS_DEVICE", dialog: "notifications" },
  { id: "notify_mods", label: "NOTIFY_MODS", summary: "NOTIFY_MODS_SUMMARY", section: "device", group: "SETTINGS_DEVICE", dialog: "notifications" },
  { id: "notify_battery", label: "NOTIFY_BATTERY", summary: "NOTIFY_BATTERY_SUMMARY", section: "device", group: "SETTINGS_DEVICE", dialog: "notifications" },
  { id: "notify_unplugged", label: "NOTIFY_UNPLUGGED", summary: "NOTIFY_UNPLUGGED_SUMMARY", section: "device", group: "SETTINGS_DEVICE", dialog: "notifications" },
  { id: "battery_border", label: "BATTERY_BORDER", summary: "BATTERY_BORDER_SUMMARY", section: "device", group: "SETTINGS_DEVICE", dialog: "notifications" },
  { id: "battery_indicator", label: "BATTERY_INDICATOR", summary: "BATTERY_INDICATOR_SUMMARY", available: () => desktop.ownTitleBar, section: "device", group: "SETTINGS_DEVICE", dialog: "notifications" },

  { id: "environments", label: "ENVIRONMENTS", value: environmentValue, section: "server", group: "SETTINGS_CONNECTIVITY", dialog: "environments" },

  { id: "security_key", label: "SECURITY_KEY", value: securityKeyValue, available: keyGated, section: "server", group: "SETTINGS_SERVER", dialog: "security_key" },
  { id: "generation", label: "GENERATION", value: generationValue, section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "model", label: "MODEL", value: modelValue, section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "effort", label: "EFFORT", value: effortValue, section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "ultracode", label: "ULTRACODE", summary: "ULTRACODE_DESC", available: ultracodeAvailable, section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "subagent_effort", label: "SUBAGENT_EFFORT", summary: "SUBAGENT_EFFORT_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "output_style", label: "OUTPUT_STYLE", value: outputStyleValue, section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "chat_language", label: "CHAT_LANGUAGE", value: chatLanguageValue, section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "instruction_files", label: "INSTRUCTION_FILES", summary: "INSTRUCTION_FILES_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "fast_mode", label: "FAST_MODE", summary: "FAST_MODE_DESC", available: fastModeAvailable, section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "streaming", label: "STREAMING", summary: "STREAMING_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "quick_reply", label: "QUICK_REPLY", summary: "QUICK_REPLY_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "task_tools", label: "TASK_TOOLS", summary: "TASK_TOOLS_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "code_mode", label: "CODE_MODE", summary: "CODE_MODE_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "always_thinking", label: "ALWAYS_THINKING", summary: "ALWAYS_THINKING_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "block_outside_writes", label: "BLOCK_OUTSIDE_WRITES", summary: "BLOCK_OUTSIDE_WRITES_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "auto_compact", label: "AUTO_COMPACT", summary: "AUTO_COMPACT_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "precompute_compact", label: "PRECOMPUTE_COMPACT", summary: "PRECOMPUTE_COMPACT_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "generation" },
  { id: "auto_compact_window", label: "AUTO_COMPACT_WINDOW", summary: "AUTO_COMPACT_WINDOW_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "generation" },

  { id: "tools", label: "TOOLS", summary: "MCP_TOOLS_DESC", value: toolsValue, section: "server", group: "SETTINGS_SERVER", dialog: "tools" },
  { id: "browser_view", label: "BROWSER_VIEW", summary: "BROWSER_VIEW_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "tools" },
  { id: "drawings", label: "DRAWINGS", summary: "DRAWINGS_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "tools" },
  { id: "agents", label: "AGENTS", value: agentsValue, section: "server", group: "SETTINGS_SERVER", dialog: "agents" },
  { id: "databases", label: "DATABASES", summary: "DATABASE_DRIVERS", section: "server", group: "SETTINGS_SERVER", dialog: "drivers" },

  { id: "permissions", label: "PERMISSIONS", value: permissionValue, section: "server", group: "SETTINGS_SERVER", dialog: "permissions" },

  { id: "privacy", label: "PRIVACY", summary: "PRIVACY_SUMMARY", section: "server", group: "SETTINGS_SERVER", dialog: "privacy" },
  { id: "remote_control", label: "REMOTE_CONTROL", summary: "REMOTE_CONTROL_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "privacy" },
  { id: "co_authored", label: "CO_AUTHORED", summary: "CO_AUTHORED_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "privacy" },
  { id: "session_upload", label: "SESSION_UPLOAD", summary: "SESSION_UPLOAD_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "privacy" },
  { id: "data_sharing", label: "DATA_SHARING", summary: "DATA_SHARING_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "privacy" },
  { id: "error_reports", label: "ERROR_REPORTS", summary: "ERROR_REPORTS_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "privacy" },

  { id: "visibility", label: "VISIBILITY", summary: "VISIBILITY_SUMMARY", section: "server", group: "SETTINGS_SERVER", dialog: "visibility" },
  { id: "simple_mode", label: "SIMPLE_MODE", summary: "SIMPLE_MODE_SUMMARY", section: "server", group: "SETTINGS_SERVER", dialog: "visibility" },
  { id: "show_tokens", label: "SHOW_TOKENS", summary: "SHOW_TOKENS_SUMMARY", section: "server", group: "SETTINGS_SERVER", dialog: "visibility" },
  { id: "show_timings", label: "SHOW_TIMINGS", summary: "SHOW_TIMINGS_SUMMARY", section: "server", group: "SETTINGS_SERVER", dialog: "visibility" },
  { id: "group_steps", label: "STEPS", section: "server", group: "SETTINGS_SERVER", dialog: "visibility" },
  { id: "show_thinking", label: "THOUGHT", section: "server", group: "SETTINGS_SERVER", dialog: "visibility" },
  { id: "show_tool_use", label: "TOOLS", section: "server", group: "SETTINGS_SERVER", dialog: "visibility" },
  { id: "show_file_change", label: "FILE_CHANGES", section: "server", group: "SETTINGS_SERVER", dialog: "visibility" },
  { id: "show_hooks", label: "HOOKS", section: "server", group: "SETTINGS_SERVER", dialog: "visibility" },
  { id: "show_notices", label: "NOTICES", section: "server", group: "SETTINGS_SERVER", dialog: "visibility" },
  { id: "show_compact", label: "COMPACTED", section: "server", group: "SETTINGS_SERVER", dialog: "visibility" },

  { id: "chats", label: "CHATS", value: chatsValue, section: "server", group: "SETTINGS_SERVER", dialog: "chats" },
  { id: "trash", label: "TRASH", summary: "TRASH_HINT", section: "server", group: "SETTINGS_SERVER", dialog: "chats" },
  { id: "retention", label: "RETENTION_DAYS", summary: "RETENTION_DAYS_HINT", section: "server", group: "SETTINGS_SERVER", dialog: "chats" },
  { id: "retention_never", label: "RETENTION_NEVER", summary: "RETENTION_NEVER_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "chats" },

  { id: "sessions", label: "SESSIONS", value: sessionsValue, section: "server", group: "SETTINGS_SERVER", dialog: "sessions" },
  { id: "persistent_sessions", label: "PERSISTENT_SESSIONS", summary: "PERSISTENT_SESSIONS_DESC", section: "server", group: "SETTINGS_SERVER", dialog: "sessions" },
  { id: "session_grace", label: "SESSION_GRACE", summary: "SESSION_GRACE_HINT", section: "server", group: "SETTINGS_SERVER", dialog: "sessions" },
  { id: "session_limit", label: "SESSION_LIMIT", summary: "SESSION_LIMIT_HINT", section: "server", group: "SETTINGS_SERVER", dialog: "sessions" },
  { id: "memory_reserve", label: "MEMORY_RESERVE", summary: "MEMORY_RESERVE_HINT", section: "server", group: "SETTINGS_SERVER", dialog: "sessions" },
  { id: "shared", label: "SHARED", value: sharedValue, section: "server", group: "SETTINGS_SERVER", dialog: "shared" },
  { id: "temp_days", label: "TEMP_DEFAULT", summary: "TEMP_DEFAULT_HINT", section: "server", group: "SETTINGS_SERVER", dialog: "shared" },
  { id: "mod_surfaces", label: "MODS", summary: "MOD_SURFACES_DESC", section: "server", group: "SETTINGS_SERVER" },

  { id: "account", label: "ACCOUNT", value: accountValue, available: multipleAccounts, section: "server", group: "SETTINGS_SERVER", dialog: "account" },
  { id: "server", label: "SERVER_VERSION", section: "server", group: "SETTINGS_SERVER" },

  { id: "local_server", label: "LOCAL_SERVER", value: localServerValue, available: () => isDesktop, section: "server", group: "LOCAL_SERVER", dialog: "local_server" },
  { id: "local_server_start", label: "LOCAL_SERVER_START", available: () => isDesktop, section: "server", group: "LOCAL_SERVER" },

  { id: "service_status", label: "SERVICE_STATUS", value: serviceStatusValue, section: "claude", group: "SERVICE_STATUS" },

  { id: "cli", label: "CLI", value: cliValue, section: "claude", group: "CLI" },
  { id: "cli_source", label: "CLI_SOURCE", value: cliSourceValue, section: "claude", group: "CLI" },
  { id: "sdk", label: "SDK", value: sdkValue, section: "claude", group: "CLI" },
  { id: "sdk_auto_update", label: "SDK_AUTO_UPDATE", summary: "SDK_AUTO_UPDATE_SUMMARY", section: "claude", group: "CLI" },
  { id: "user_prompt", label: "USER_PROMPT", summary: "USER_PROMPT_SUMMARY", value: userPromptValue, section: "claude", group: "CLI", dialog: "user_prompt" },
  { id: "commit_prompt", label: "COMMIT_PROMPT", summary: "COMMIT_PROMPT_SUMMARY", section: "claude", group: "CLI", dialog: "commit_prompt" },
  { id: "project_prompt", label: "PROJECT_PROMPT", summary: "PROJECT_PROMPT_SUMMARY", available: hasProjects, section: "claude", group: "CLI", dialog: "project_prompt" },

  { id: "plugins", label: "PLUGINS", value: pluginsValue, section: "claude", group: "EXTENSIONS" },
  { id: "skills", label: "SKILLS", value: skillsValue, section: "claude", group: "EXTENSIONS" },
  { id: "mcp", label: "MCP_SERVERS", value: mcpValue, section: "claude", group: "EXTENSIONS" },
  { id: "hooks", label: "HOOKS", value: hooksValue, section: "claude", group: "EXTENSIONS" },
  { id: "marketplaces", label: "MARKETPLACES", value: marketplacesValue, section: "claude", group: "EXTENSIONS" },
  { id: "styles", label: "STYLES", value: outputStyleValue, section: "claude", group: "CUSTOMIZATION" },
  { id: "commands", label: "COMMANDS", value: commandsValue, section: "claude", group: "CUSTOMIZATION" },
  { id: "claude_agents", label: "CLAUDE_AGENTS", value: claudeAgentsValue, section: "claude", group: "CUSTOMIZATION" },
  { id: "memories", label: "MEMORIES", value: memoriesValue, section: "claude", group: "CUSTOMIZATION" },

  { id: "usage", label: "USAGE", section: "claude", group: "USAGE" },
  { id: "accounts", label: "ACCOUNTS", section: "claude", group: "ACCOUNTS" },
  { id: "account_context", label: "ACCOUNT_CONTEXT", summary: "ACCOUNT_CONTEXT_SUMMARY", available: hasProviderAccount, section: "claude", group: "ACCOUNTS" },

  { id: "export", label: "EXPORT_SETTINGS", summary: "EXPORT_SETTINGS_SUMMARY", section: "recovery", group: "SETTINGS_RECOVERY", dialog: "export" },
  { id: "import", label: "IMPORT_SETTINGS", summary: "IMPORT_SETTINGS_SUMMARY", section: "recovery", group: "SETTINGS_RECOVERY", dialog: "import" },
  { id: "drive", label: "DRIVE_BACKUP", summary: "DRIVE_BACKUP_SUMMARY", available: driveAvailable, section: "recovery", group: "SETTINGS_RECOVERY", dialog: "drive" },
  { id: "reset", label: "RESET_SETTINGS", summary: "RESET_SETTINGS_SUMMARY", section: "recovery", group: "SETTINGS_RECOVERY", dialog: "reset" },

  { id: "about", label: "APP_NAME", section: "about", group: "ABOUT" },
  { id: "install", label: "INSTALL_APP", summary: "INSTALL_APP_SUMMARY", available: () => webApp.offered, section: "about", group: "ABOUT" },
  { id: "support", label: "SUPPORT_CREATOR", section: "about", group: "ABOUT" },
  { id: "repository", label: "REPOSITORY", section: "about", group: "ABOUT" },
  { id: "report_problem", label: "REPORT_PROBLEM", section: "about", group: "ABOUT" },
  { id: "privacy_policy", label: "PRIVACY_POLICY", section: "about", group: "ABOUT" },
  { id: "terms", label: "TERMS_OF_SERVICE", section: "about", group: "ABOUT" },
];

const SHORTCUT_ENTRIES: SettingsEntry[] = SHORTCUTS.map((shortcut) => ({
  id: `shortcut.${shortcut.id}`,
  label: shortcut.label,
  value: () => describe(shortcuts.keys(shortcut.id)) || t("SHORTCUTS_UNASSIGNED"),
  section: "device",
  group: "SHORTCUTS",
  dialog: "shortcuts",
}));

const toolEntries = (): SettingsEntry[] => {
  const seen = new Map<string, SettingsEntry>();
  for (const tool of serverSettings.capabilities?.mcpTools ?? []) {
    const key = tool.group ?? tool.name;
    if (seen.has(key)) continue;
    seen.set(key, {
      id: `tool.${key}`,
      label: key,
      summary: (tool.group ? tool.groupDescription : tool.description) || undefined,
      section: "server",
      group: "TOOLS",
      dialog: "tools",
    });
  }
  return [...seen.values()];
};

const environmentEntries = (): SettingsEntry[] =>
  backend.environments.map((profile) => ({
    id: `environment.${profile.id}`,
    label: profile.name,
    value: () => address(profile),
    section: "server",
    group: "SETTINGS_CONNECTIVITY",
    dialog: "environments",
  }));

const accountEntries = (): SettingsEntry[] =>
  (serverSettings.capabilities?.accounts ?? []).map((account) => ({
    id: `account.${account.id}`,
    label: account.label,
    available: multipleAccounts,
    section: "server",
    group: "SETTINGS_SERVER",
    dialog: "account",
  }));

const ACCOUNT_PREFIX = "claude_account.";

export const accountIdOf = (target: string | null): string =>
  target?.startsWith(ACCOUNT_PREFIX) ? target.slice(ACCOUNT_PREFIX.length) : "";

const claudeAccountEntries = (): SettingsEntry[] =>
  accountsStore.items.map((account) => ({
    id: `${ACCOUNT_PREFIX}${account.id}`,
    label: account.label,
    value: () => accountSummary(account),
    section: "claude",
    group: "ACCOUNTS",
    dialog: "account_actions",
  }));

const permissionEntries = (): SettingsEntry[] =>
  (serverSettings.capabilities?.permissionModes ?? []).map((mode) => ({
    id: `permission.${mode.id}`,
    label: mode.label,
    section: "server",
    group: "SETTINGS_SERVER",
    dialog: "permissions",
  }));

const allEntries = (): SettingsEntry[] => [
  ...SETTINGS_ROWS,
  ...SHORTCUT_ENTRIES,
  ...toolEntries(),
  ...environmentEntries(),
  ...accountEntries(),
  ...claudeAccountEntries(),
  ...permissionEntries(),
];

export const entryFor = (id: string | null): SettingsEntry | undefined =>
  allEntries().find((entry) => entry.id === id);

export const sectionLabel = (id: SettingsSection): string =>
  SETTINGS_SECTIONS.find((section) => section.id === id)?.label ?? id;

export const rowHint = (id: string): string => {
  const entry = entryFor(id);
  return entry ? entryHint(entry) : "";
};

export const entryText = (entry: SettingsEntry): string =>
  entry.value?.() || (entry.summary ? t(entry.summary) : "");

export const entryHint = (entry: SettingsEntry): string => {
  const text = entryText(entry);
  if (text) return text;
  const holder = entry.dialog ? entryFor(entry.dialog) : undefined;
  const place = t(holder?.label ?? entry.group);
  return place === t(entry.label) || place === t(sectionLabel(entry.section)) ? "" : place;
};

const score = (entry: SettingsEntry, query: string): number => {
  const fields = [t(entry.label), entry.summary ? t(entry.summary) : "", t(entry.group)];
  const scores = fields.map((field) => rankLabel(field, query)).filter((value) => value >= 0);
  return scores.length ? Math.min(...scores) : -1;
};

export const searchSettings = (query: string): SettingsEntry[] => {
  if (!query.trim()) return [];
  return allEntries().filter((entry) => entry.available?.() !== false)
    .map((entry) => ({ entry, score: score(entry, query) }))
    .filter((item) => item.score >= 0)
    .sort((a, b) => a.score - b.score)
    .map((item) => item.entry);
};
