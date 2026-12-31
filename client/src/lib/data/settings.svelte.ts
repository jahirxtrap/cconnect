import { companionStore, store, windowStore } from "$lib/platform/storage";
import { CLIENT_DEFAULTS, CLIENT_SETTINGS, LEGACY_KEYS, PER_WINDOW_KEYS } from "./settingsRegistry";

export type ChatOpenMode = "interface" | "terminal";

export const OPEN_PLACES = ["beside", "over", "full"] as const;

export type OpenPlace = (typeof OPEN_PLACES)[number];

export type ChatTerminalScreen = "fullscreen" | "classic";

export type CompanionBarSide = "right" | "left";

export interface VisibilityPrefs {
  simple: boolean | null;
  steps: boolean | null;
  tokens: boolean | null;
  timings: boolean | null;
  thinking: string | null;
  tool_use: string | null;
  file_change: string | null;
  hooks: string | null;
  notices: string | null;
  compact: string | null;
}

export interface BrowserShield {
  enabled: boolean;
  lists: string[];
  allowed: string[];
}

export interface BrowserProxy {
  mode: string;
  url: string;
  bypass: string;
}

export interface BrowserFavorite {
  url: string;
  title: string;
  icon: string;
}

const favoriteOf = (value: unknown): BrowserFavorite | null => {
  if (!value || typeof value !== "object") return null;
  const item = value as Record<string, unknown>;
  if (typeof item.url !== "string" || !item.url) return null;
  return {
    url: item.url,
    title: typeof item.title === "string" ? item.title : "",
    icon: typeof item.icon === "string" ? item.icon : "",
  };
};

export interface DiscordPrefs {
  enabled: boolean;
  status: boolean;
  time: boolean;
  model: boolean;
  environment: boolean;
  project: boolean;
  chatTitle: boolean;
  hideIdle: boolean;
}

const DISCORD_KEYS: Record<keyof DiscordPrefs, string> = {
  enabled: "discord_presence",
  status: "discord_status",
  time: "discord_time",
  model: "discord_model",
  environment: "discord_environment",
  project: "discord_project",
  chatTitle: "discord_chat_title",
  hideIdle: "discord_hide_idle",
};

const KINDS = new Map(CLIENT_SETTINGS.map((setting) => [setting.key, setting.kind]));

const storeOf = (key: string) => (PER_WINDOW_KEYS.has(key) ? windowStore : store);

class Settings {
  #read<T>(key: string): T {
    const fallback = CLIENT_DEFAULTS[key];
    const legacy = LEGACY_KEYS.get(key);
    return storeOf(key).get(key, legacy ? store.get(legacy, fallback) : fallback) as T;
  }

  #write(key: string, value: unknown) {
    storeOf(key).set(key, value);
  }

  #list(key: string): string[] {
    return this.#read<string>(key).split(",").filter(Boolean);
  }

  exported(key: string): unknown {
    return KINDS.get(key) === "strings" ? this.#list(key) : this.#read(key);
  }

  isDefault(key: string): boolean {
    return this.#read(key) === CLIENT_DEFAULTS[key];
  }

  restore(key: string): void {
    this.#write(key, CLIENT_DEFAULTS[key]);
  }

  adopt(key: string, value: unknown): void {
    this.#write(key, KINDS.get(key) === "strings" ? (value as string[]).join(",") : value);
  }

  #readFlag(key: string): boolean | null {
    const value = this.#read<string>(key);
    return value === "" ? null : value === "on";
  }

  #writeFlag(key: string, value: boolean | null) {
    this.#write(key, value === null ? "" : value ? "on" : "off");
  }

  get visibility(): VisibilityPrefs {
    return {
      simple: this.#readFlag("visibility_simple"),
      steps: this.#readFlag("visibility_steps"),
      tokens: this.#readFlag("visibility_tokens"),
      timings: this.#readFlag("visibility_timings"),
      thinking: this.#read<string>("visibility_thinking") || null,
      tool_use: this.#read<string>("visibility_tool_use") || null,
      file_change: this.#read<string>("visibility_file_change") || null,
      hooks: this.#read<string>("visibility_hooks") || null,
      notices: this.#read<string>("visibility_notices") || null,
      compact: this.#read<string>("visibility_compact") || null,
    };
  }

  set visibility(value: VisibilityPrefs) {
    this.#writeFlag("visibility_simple", value.simple);
    this.#writeFlag("visibility_steps", value.steps);
    this.#writeFlag("visibility_tokens", value.tokens);
    this.#writeFlag("visibility_timings", value.timings);
    this.#write("visibility_thinking", value.thinking ?? "");
    this.#write("visibility_tool_use", value.tool_use ?? "");
    this.#write("visibility_file_change", value.file_change ?? "");
    this.#write("visibility_hooks", value.hooks ?? "");
    this.#write("visibility_notices", value.notices ?? "");
    this.#write("visibility_compact", value.compact ?? "");
  }

  get notifyTaskDone() {
    return this.#read<boolean>("notify_task_done");
  }
  set notifyTaskDone(value: boolean) {
    this.#write("notify_task_done", value);
  }

  get notifyInteraction() {
    return this.#read<boolean>("notify_interaction");
  }
  set notifyInteraction(value: boolean) {
    this.#write("notify_interaction", value);
  }

  get notifyClaude() {
    return this.#read<boolean>("notify_claude");
  }
  set notifyClaude(value: boolean) {
    this.#write("notify_claude", value);
  }

  get notifyMods() {
    return this.#read<boolean>("notify_mods");
  }
  set notifyMods(value: boolean) {
    this.#write("notify_mods", value);
  }

  get notifyBattery() {
    return this.#read<boolean>("notify_battery");
  }
  set notifyBattery(value: boolean) {
    this.#write("notify_battery", value);
  }

  get notifyUnplugged() {
    return this.#read<boolean>("notify_unplugged");
  }
  set notifyUnplugged(value: boolean) {
    this.#write("notify_unplugged", value);
  }

  get batteryBorder() {
    return this.#read<boolean>("battery_border");
  }
  set batteryBorder(value: boolean) {
    this.#write("battery_border", value);
  }

  get batteryIndicator() {
    return this.#read<boolean>("battery_indicator");
  }
  set batteryIndicator(value: boolean) {
    this.#write("battery_indicator", value);
  }

  get markdownPreviewFormatted() {
    return this.#read<boolean>("markdown_preview_formatted");
  }
  set markdownPreviewFormatted(value: boolean) {
    this.#write("markdown_preview_formatted", value);
  }

  get codeLineNumbers() {
    return this.#read<boolean>("code_line_numbers");
  }
  set codeLineNumbers(value: boolean) {
    this.#write("code_line_numbers", value);
  }

  get mediaVolume() {
    return this.#read<number>("media_volume");
  }
  set mediaVolume(value: number) {
    this.#write("media_volume", value);
  }

  get mediaMuted() {
    return this.#read<boolean>("media_muted");
  }
  set mediaMuted(value: boolean) {
    this.#write("media_muted", value);
  }

  get projectDiff() {
    return this.#read<boolean>("project_diff");
  }
  set projectDiff(value: boolean) {
    this.#write("project_diff", value);
  }

  get projectChangedOnly() {
    return this.#read<boolean>("project_changed_only");
  }
  set projectChangedOnly(value: boolean) {
    this.#write("project_changed_only", value);
  }

  get openFiles(): OpenPlace {
    return this.#read<OpenPlace>("open_files");
  }
  set openFiles(value: OpenPlace) {
    this.#write("open_files", value);
  }

  get chatFullWidth() {
    return this.#read<boolean>("chat_full_width");
  }
  set chatFullWidth(value: boolean) {
    this.#write("chat_full_width", value);
  }

  get chatOpenMode(): ChatOpenMode {
    return this.#read<string>("chat_open_mode") === "terminal" ? "terminal" : "interface";
  }
  set chatOpenMode(value: ChatOpenMode) {
    this.#write("chat_open_mode", value);
  }

  get chatTerminalScreen(): ChatTerminalScreen {
    return this.#read<string>("chat_terminal_screen") === "classic" ? "classic" : "fullscreen";
  }
  set chatTerminalScreen(value: ChatTerminalScreen) {
    this.#write("chat_terminal_screen", value);
  }

  get backgroundVeil() {
    return this.#read<boolean>("background_veil");
  }
  set backgroundVeil(value: boolean) {
    this.#write("background_veil", value);
  }

  get projectCommitOpen() {
    return this.#read<boolean>("project_commit_open");
  }
  set projectCommitOpen(value: boolean) {
    this.#write("project_commit_open", value);
  }

  get projectCommitHeight() {
    return this.#read<number>("project_commit_height");
  }
  set projectCommitHeight(value: number) {
    this.#write("project_commit_height", value);
  }

  get showTimestamps() {
    return this.#read<boolean>("show_timestamps");
  }
  set showTimestamps(value: boolean) {
    this.#write("show_timestamps", value);
  }

  get showScrollDate() {
    return this.#read<boolean>("show_scroll_date");
  }
  set showScrollDate(value: boolean) {
    this.#write("show_scroll_date", value);
  }

  get showElapsedTime() {
    return this.#read<boolean>("show_elapsed_time");
  }
  set showElapsedTime(value: boolean) {
    this.#write("show_elapsed_time", value);
  }

  get showLastUsed() {
    return this.#read<boolean>("show_last_used");
  }
  set showLastUsed(value: boolean) {
    this.#write("show_last_used", value);
  }

  get showScriptActions() {
    return this.#read<boolean>("show_script_actions");
  }
  set showScriptActions(value: boolean) {
    this.#write("show_script_actions", value);
  }

  get confirmExternalLinks() {
    return this.#read<boolean>("confirm_external_links");
  }
  set confirmExternalLinks(value: boolean) {
    this.#write("confirm_external_links", value);
  }

  get collapsedCategories(): string[] {
    return this.#list("collapsed_categories");
  }
  set collapsedCategories(value: string[]) {
    this.#write("collapsed_categories", value.join(","));
  }

  get hiddenCategories(): string[] {
    return this.#list("hidden_categories");
  }
  set hiddenCategories(value: string[]) {
    this.#write("hidden_categories", value.join(","));
  }

  get hiddenProjects(): string[] {
    return this.#list("hidden_projects");
  }
  set hiddenProjects(value: string[]) {
    this.#write("hidden_projects", value.join(","));
  }

  get paneSections(): string[] {
    return this.#list("pane_sections");
  }
  set paneSections(value: string[]) {
    this.#write("pane_sections", value.join(","));
  }

  get leftExpanded() {
    return this.#read<boolean>("left_expanded");
  }
  set leftExpanded(value: boolean) {
    this.#write("left_expanded", value);
  }

  get leftWidth() {
    return this.#read<number>("left_width");
  }
  set leftWidth(value: number) {
    this.#write("left_width", value);
  }

  get rightWidth() {
    return this.#read<number>("right_width");
  }
  set rightWidth(value: number) {
    this.#write("right_width", value);
  }

  get paneBar(): string[] {
    return this.#list("pane_bar");
  }
  set paneBar(value: string[]) {
    this.#write("pane_bar", value.join(","));
  }

  get paneMenu(): string[] {
    return this.#list("pane_menu");
  }
  set paneMenu(value: string[]) {
    this.#write("pane_menu", value.join(","));
  }

  get minimizeToTray() {
    return this.#read<boolean>("minimize_to_tray");
  }
  set minimizeToTray(value: boolean) {
    this.#write("minimize_to_tray", value);
  }

  get companionBarSide(): CompanionBarSide {
    return this.#read<string>("companion_bar_side") === "left" ? "left" : "right";
  }
  set companionBarSide(value: CompanionBarSide) {
    this.#write("companion_bar_side", value);
  }

  get companionScrollbars() {
    return this.#read<boolean>("companion_scrollbars");
  }
  set companionScrollbars(value: boolean) {
    this.#write("companion_scrollbars", value);
  }

  get companionKeepAlive() {
    return this.#read<boolean>("companion_keep_alive");
  }
  set companionKeepAlive(value: boolean) {
    this.#write("companion_keep_alive", value);
  }

  get speechAutoRead() {
    return this.#read<string>("speech_auto_read");
  }
  set speechAutoRead(value: string) {
    this.#write("speech_auto_read", value);
  }

  get speechVoice() {
    return this.#read<string>("speech_voice");
  }
  set speechVoice(value: string) {
    this.#write("speech_voice", value);
  }

  get speechRate() {
    return this.#read<number>("speech_rate");
  }
  set speechRate(value: number) {
    this.#write("speech_rate", value);
  }

  get modBandHandle() {
    return this.#read<boolean>("mod_band_handle");
  }
  set modBandHandle(value: boolean) {
    this.#write("mod_band_handle", value);
  }

  get browserShield(): BrowserShield {
    return {
      enabled: this.#read<boolean>("browser_adblock"),
      lists: this.#list("browser_adblock_lists"),
      allowed: this.#list("browser_adblock_allowed"),
    };
  }
  set browserShield(value: BrowserShield) {
    this.#write("browser_adblock", value.enabled);
    this.#write("browser_adblock_lists", value.lists.join(","));
    this.#write("browser_adblock_allowed", value.allowed.join(","));
  }

  get browserProxy(): BrowserProxy {
    return {
      mode: this.#read<string>("browser_proxy"),
      url: this.#read<string>("browser_proxy_url"),
      bypass: this.#read<string>("browser_proxy_bypass"),
    };
  }
  set browserProxy(value: BrowserProxy) {
    this.#write("browser_proxy", value.mode);
    this.#write("browser_proxy_url", value.url);
    this.#write("browser_proxy_bypass", value.bypass);
  }

  get browserViewport() {
    return this.#read<string>("browser_viewport");
  }
  set browserViewport(value: string) {
    this.#write("browser_viewport", value);
  }

  get browserZoom(): Record<string, number> {
    const value = this.#read<unknown>("browser_zoom");
    if (!value || typeof value !== "object" || Array.isArray(value)) return {};
    return Object.fromEntries(Object.entries(value).filter(([, zoom]) => typeof zoom === "number"));
  }
  set browserZoom(value: Record<string, number>) {
    this.#write("browser_zoom", value);
  }

  get pageZoom() {
    return this.#read<number>("page_zoom");
  }
  set pageZoom(value: number) {
    this.#write("page_zoom", value);
  }

  get browserFavorites(): BrowserFavorite[] {
    const value = this.#read<unknown>("browser_favorites");
    return Array.isArray(value) ? value.map(favoriteOf).filter((item): item is BrowserFavorite => item !== null) : [];
  }
  set browserFavorites(value: BrowserFavorite[]) {
    this.#write("browser_favorites", value);
  }

  get modBandHidden() {
    return this.#read<boolean>("mod_band_hidden");
  }
  set modBandHidden(value: boolean) {
    this.#write("mod_band_hidden", value);
  }

  get discord(): DiscordPrefs {
    return {
      enabled: this.#read<boolean>("discord_presence"),
      status: this.#read<boolean>("discord_status"),
      time: this.#read<boolean>("discord_time"),
      model: this.#read<boolean>("discord_model"),
      environment: this.#read<boolean>("discord_environment"),
      project: this.#read<boolean>("discord_project"),
      chatTitle: this.#read<boolean>("discord_chat_title"),
      hideIdle: this.#read<boolean>("discord_hide_idle"),
    };
  }

  setDiscord<K extends keyof DiscordPrefs>(field: K, value: boolean) {
    this.#write(DISCORD_KEYS[field], value);
  }

  get tabsState() {
    return this.#read<string>("tabs_state");
  }
  set tabsState(value: string) {
    this.#write("tabs_state", value);
  }

  get tabsActive() {
    return this.#read<string>("tabs_active");
  }
  set tabsActive(value: string) {
    this.#write("tabs_active", value);
  }

  get rightPane() {
    return this.#read<string>("right_pane");
  }
  set rightPane(value: string) {
    this.#write("right_pane", value);
  }

  get mainRightPane() {
    return store.get("right_pane", "");
  }

  get companionFront() {
    return {
      rightPane: companionStore.get("right_pane", ""),
      tab: companionStore.get("tabs_active", ""),
      agentTab: companionStore.get<{ center?: string }>("agent_active", {}).center ?? "",
    };
  }

  get agentPane() {
    return this.#read<string>("agent_pane");
  }
  set agentPane(value: string) {
    this.#write("agent_pane", value);
  }

  get agentActive() {
    return this.#read<{ center?: string; right?: string }>("agent_active");
  }
  set agentActive(value: { center?: string; right?: string }) {
    this.#write("agent_active", value);
  }

  get agentLast() {
    return this.#read<string>("agent_last");
  }
  set agentLast(value: string) {
    this.#write("agent_last", value);
  }

  get agentFolders() {
    return this.#read<Record<string, string>>("agent_folders");
  }
  set agentFolders(value: Record<string, string>) {
    this.#write("agent_folders", value);
  }

  get sharedSortField() {
    return this.#read<string>("shared_sort_field");
  }
  set sharedSortField(value: string) {
    this.#write("shared_sort_field", value);
  }

  get sharedHiddenKinds(): string[] {
    return this.#list("shared_hidden_kinds");
  }
  set sharedHiddenKinds(value: string[]) {
    this.#write("shared_hidden_kinds", value.join(","));
  }

  get sharedShowHidden() {
    return this.#read<boolean>("shared_show_hidden");
  }
  set sharedShowHidden(value: boolean) {
    this.#write("shared_show_hidden", value);
  }

  get sharedSortAscending() {
    return this.#read<boolean>("shared_sort_ascending");
  }
  set sharedSortAscending(value: boolean) {
    this.#write("shared_sort_ascending", value);
  }

  get localServerEnabled() {
    return this.#read<boolean>("local_server_enabled");
  }
  set localServerEnabled(value: boolean) {
    this.#write("local_server_enabled", value);
  }

  get localServerDir() {
    return this.#read<string>("local_server_dir");
  }
  set localServerDir(value: string) {
    this.#write("local_server_dir", value);
  }

  get localServerSource() {
    return this.#read<string>("local_server_source") || (this.localServerDir ? "python" : "native");
  }
  set localServerSource(value: string) {
    this.#write("local_server_source", value);
  }

  get localServerCommandPath() {
    return this.#read<string>("local_server_command_path");
  }
  set localServerCommandPath(value: string) {
    this.#write("local_server_command_path", value);
  }

  get localServerPython() {
    return this.#read<string>("local_server_python");
  }
  set localServerPython(value: string) {
    this.#write("local_server_python", value);
  }

  get localServerPythonPath() {
    return this.#read<string>("local_server_python_path");
  }
  set localServerPythonPath(value: string) {
    this.#write("local_server_python_path", value);
  }

  get localServerMode() {
    return this.#read<string>("local_server_mode");
  }
  set localServerMode(value: string) {
    this.#write("local_server_mode", value);
  }

  get localServerPublicHost() {
    return this.#read<string>("local_server_public_host");
  }
  set localServerPublicHost(value: string) {
    this.#write("local_server_public_host", value);
  }

  get environmentLocked() {
    return this.#read<boolean>("environment_locked");
  }
  set environmentLocked(value: boolean) {
    this.#write("environment_locked", value);
  }

  get skippedRelease() {
    return this.#read<string>("skipped_release");
  }
  set skippedRelease(value: string) {
    this.#write("skipped_release", value);
  }
}

export const settings = new Settings();
