import { securityKeys } from "$lib/data/securityKeys.svelte";
import { backend } from "./backend.svelte";
import { createHttp, type HttpClient } from "./http";
import { serverDefaults } from "$lib/data/serverDefaults.svelte";

export const RETENTION_FOREVER_DAYS = 36500;

type Field = {
  effective?: unknown;
  default?: unknown;
  minimum?: unknown;
  maximum?: unknown;
  choices?: unknown;
  inherited?: unknown;
};
export type SettingsWire = Record<string, Field | undefined>;

const boundOf = (wire: SettingsWire, key: string, bound: "minimum" | "maximum"): number | null =>
  typeof wire[key]?.[bound] === "number" ? (wire[key]![bound] as number) : null;

const boundNum = (wire: SettingsWire, key: string, bound: "minimum" | "maximum", fallback: number): number =>
  boundOf(wire, key, bound) ?? fallback;

const effective = <T>(wire: SettingsWire, key: string, kind: string, fallback: T): T => {
  const field = wire[key];
  if (!field) return fallback;
  if (typeof field.effective === kind) return field.effective as T;
  if (typeof field.default === kind) return field.default as T;
  return fallback;
};

const effectiveStr = (wire: SettingsWire, key: string, fallback: string): string =>
  effective(wire, key, "string", fallback);

const effectiveBool = (wire: SettingsWire, key: string, fallback: boolean): boolean =>
  effective(wire, key, "boolean", fallback);

const configured = <T>(wire: SettingsWire, key: string, kind: string): T | null =>
  typeof wire[key]?.effective === kind ? (wire[key]!.effective as T) : null;

const effectiveFlag = (wire: SettingsWire, key: string): boolean | null => configured(wire, key, "boolean");

const effectiveNum = (wire: SettingsWire, key: string, fallback: number): number =>
  effective(wire, key, "number", fallback);

const choicesOf = (wire: SettingsWire, key: string): string[] => {
  const choices = wire[key]?.choices;
  return Array.isArray(choices) ? choices.filter((choice): choice is string => typeof choice === "string") : [];
};

const numberChoicesOf = (wire: SettingsWire, key: string): number[] => {
  const choices = wire[key]?.choices;
  return Array.isArray(choices) ? choices.filter((choice): choice is number => typeof choice === "number") : [];
};

const inheritedOf = <T>(wire: SettingsWire, key: string, kind: string): T | null =>
  typeof wire[key]?.inherited === kind ? (wire[key]!.inherited as T) : null;

export const parseSettings = (wire: SettingsWire) => ({
  account: effectiveStr(wire, "account", ""),
  model: effectiveStr(wire, "model", "default"),
  effort: effectiveStr(wire, "effort", "xhigh"),
  ultracode: effectiveBool(wire, "ultracode", false),
  permissionMode: effectiveStr(wire, "permission_mode", "bypassPermissions"),
  streaming: effectiveBool(wire, "streaming", true),
  quickReply: effectiveBool(wire, "quick_reply", false),
  todoTools: effectiveBool(wire, "todo_tools", false),
  codeMode: effectiveBool(wire, "code_mode", false),
  browserView: effectiveBool(wire, "browser_view", false),
  suggestions: effectiveBool(wire, "suggestions", true),
  drawings: effectiveBool(wire, "drawings", false),
  sdkAutoUpdate: effectiveBool(wire, "sdk_auto_update", true),
  persistentSessions: effectiveBool(wire, "persistent_sessions", true),
  sessionGrace: effectiveNum(wire, "session_grace", 300),
  sessionLimit: effectiveNum(wire, "session_limit", 10),
  memoryReserve: effectiveNum(wire, "memory_reserve", 2048),
  modSurfaces: wire.mod_surfaces ? effectiveBool(wire, "mod_surfaces", true) : null,
  outputStyle: effectiveStr(wire, "output_style", "default"),
  mcpDisabled: effectiveStr(wire, "mcp_disabled", ""),
  showThinking: effectiveStr(wire, "show_thinking", "full"),
  showToolUse: effectiveStr(wire, "show_tool_use", "label"),
  showFileChange: effectiveStr(wire, "show_file_change", "full"),
  showHooks: effectiveStr(wire, "show_hooks", "full"),
  showNotices: effectiveStr(wire, "show_notices", "off"),
  showCompact: effectiveStr(wire, "show_compact", "full"),
  showTokens: effectiveBool(wire, "show_tokens", false),
  showTimings: effectiveBool(wire, "show_timings", false),
  groupSteps: effectiveBool(wire, "group_steps", true),
  simpleMode: effectiveBool(wire, "simple_mode", false),
  chatOrder: effectiveStr(wire, "chat_order", "auto"),
  trashEnabled: effectiveBool(wire, "trash_enabled", false),
  defaultCategory: effectiveStr(wire, "default_category", ""),
  retentionDays: effectiveNum(wire, "retention_days", 30),
  retentionMin: boundNum(wire, "retention_days", "minimum", 1),
  retentionMax: boundNum(wire, "retention_days", "maximum", Number.MAX_SAFE_INTEGER),
  tempDays: effectiveNum(wire, "temp_days", 7),
  tempDayChoices: numberChoicesOf(wire, "temp_days"),
  chatLanguage: effectiveStr(wire, "chat_language", ""),
  alwaysThinking: effectiveBool(wire, "always_thinking", false),
  autoCompact: effectiveBool(wire, "auto_compact", true),
  autoCompactWindow: configured<number>(wire, "auto_compact_window", "number"),
  autoCompactWindowMin: boundOf(wire, "auto_compact_window", "minimum"),
  autoCompactWindowMax: boundOf(wire, "auto_compact_window", "maximum"),
  precomputeCompact: effectiveBool(wire, "precompute_compact", true),
  compactNoticeAnswered: effectiveBool(wire, "compact_notice_answered", false),
  instructionFiles: wire.instruction_files ? effectiveStr(wire, "instruction_files", "") : null,
  subagentEffort: effectiveStr(wire, "subagent_effort", ""),
  blockOutsideWrites: effectiveBool(wire, "block_outside_writes", false),
  remoteControl: effectiveFlag(wire, "remote_control"),
  coAuthored: effectiveBool(wire, "co_authored", true),
  sessionUpload: effectiveFlag(wire, "session_upload"),
  dataSharing: effectiveStr(wire, "data_sharing", "full"),
  dataSharingLevels: choicesOf(wire, "data_sharing"),
  dataSharingInherited: inheritedOf<string>(wire, "data_sharing", "string"),
  errorReports: effectiveBool(wire, "error_reports", true),
  errorReportsInherited: inheritedOf<boolean>(wire, "error_reports", "boolean") === false,
});

export type SettingsSnapshot = ReturnType<typeof parseSettings>;

export type SettingsPatch = Partial<SettingsSnapshot>;

const wireName = (name: string) => name.replace(/[A-Z]/g, (letter) => `_${letter.toLowerCase()}`);

const toWire = (patch: SettingsPatch) =>
  Object.fromEntries(Object.entries(patch).map(([name, value]) => [wireName(name), value]));

export const createSettingsApi = (http: HttpClient) => ({
  async get(): Promise<SettingsSnapshot | null> {
    const data = await http.get<SettingsWire>("/settings");
    return data && parseSettings(data);
  },

  async update(patch: SettingsPatch): Promise<SettingsSnapshot | null> {
    const data = await http.post<SettingsWire>("/settings", toWire(patch));
    if (data) serverDefaults.bump();
    return data && parseSettings(data);
  },

  async reset(): Promise<SettingsSnapshot | null> {
    const data = await http.post<SettingsWire>("/settings/reset");
    if (data) serverDefaults.bump();
    return data && parseSettings(data);
  },
});

export const settingsApi = createSettingsApi(
  createHttp(
    () => backend.active,
    () => (backend.active ? securityKeys.headersFor(backend.active) : {}),
  ),
);
