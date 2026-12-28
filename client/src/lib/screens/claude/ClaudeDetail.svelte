<script lang="ts" module>
  import Activity from "@lucide/svelte/icons/activity";
  import Blocks from "@lucide/svelte/icons/blocks";
  import Bot from "@lucide/svelte/icons/bot";
  import Brain from "@lucide/svelte/icons/brain";
  import FishingHook from "@lucide/svelte/icons/fishing-hook";
  import MessageSquareQuote from "@lucide/svelte/icons/message-square-quote";
  import SquareSlash from "@lucide/svelte/icons/square-slash";
  import Store from "@lucide/svelte/icons/store";
  import Unplug from "@lucide/svelte/icons/unplug";
  import Wand from "@lucide/svelte/icons/wand";
  import { CUSTOM_BUILTIN, CUSTOM_PLUGIN, MCP_USER_SOURCE } from "$lib/services/claudeApi";
  import type { IconSource } from "$lib/ui/icons";

  export const CLAUDE_KINDS = [
    "plugins",
    "marketplaces",
    "mcp",
    "skills",
    "hooks",
    "styles",
    "commands",
    "agents",
    "memories",
    "status",
  ] as const;

  export type ClaudeKind = (typeof CLAUDE_KINDS)[number];

  export const CLAUDE_GROUPS: { label: string; kinds: ClaudeKind[] }[] = [
    { label: "EXTENSIONS", kinds: ["plugins", "marketplaces", "mcp", "skills", "hooks"] },
    { label: "CUSTOMIZATION", kinds: ["styles", "commands", "agents", "memories"] },
  ];

  export const CLAUDE_MEMORY = "claude";

  const memoryOf = (kind: ClaudeKind, profile: Profile) => `${CLAUDE_MEMORY}:${kind}|${profile?.id ?? ""}`;

  export const CLAUDE_TITLES: Record<ClaudeKind, string> = {
    plugins: "PLUGINS",
    marketplaces: "MARKETPLACES",
    mcp: "MCP_SERVERS",
    skills: "SKILLS",
    hooks: "HOOKS",
    styles: "STYLES",
    commands: "COMMANDS",
    agents: "CLAUDE_AGENTS",
    memories: "MEMORIES",
    status: "SERVICE_STATUS",
  };

  export const CLAUDE_ICONS: Record<ClaudeKind, IconSource> = {
    plugins: Blocks,
    marketplaces: Store,
    mcp: Unplug,
    skills: Wand,
    hooks: FishingHook,
    styles: MessageSquareQuote,
    commands: SquareSlash,
    agents: Bot,
    memories: Brain,
    status: Activity,
  };

  const CLAUDE_EMPTY: Record<Exclude<ClaudeKind, "status">, string> = {
    plugins: "NO_PLUGINS",
    marketplaces: "NO_MARKETPLACES",
    mcp: "NO_MCP_SERVERS",
    skills: "NO_SKILLS",
    hooks: "NO_HOOKS",
    styles: "NO_STYLES",
    commands: "NO_COMMANDS",
    agents: "NO_CLAUDE_AGENTS",
    memories: "NO_MEMORIES",
  };

  const CUSTOM_SOURCES = [CUSTOM_BUILTIN, MCP_USER_SOURCE, "project", CUSTOM_PLUGIN];

  const CUSTOM_FILTER_LABELS: Record<string, string> = {
    [CUSTOM_BUILTIN]: "CUSTOM_BUILTINS",
    [MCP_USER_SOURCE]: "MCP_SOURCE_USER",
    project: "PROJECT",
    [CUSTOM_PLUGIN]: "PLUGINS",
  };

  const CUSTOM_SOURCE_LABELS: Record<string, string> = {
    [CUSTOM_BUILTIN]: "CUSTOM_BUILTIN",
    [MCP_USER_SOURCE]: "MCP_SOURCE_USER",
    project: "PROJECT",
    [CUSTOM_PLUGIN]: "PLUGIN",
  };

  export const STATUS_PAGE = "https://status.claude.com";

  const CLAUDEAI_CONNECTORS = "https://claude.ai/customize/connectors";

  const SOURCE_LABELS: Record<string, string> = {
    [MCP_USER_SOURCE]: "MCP_SOURCE_USER",
    project: "PROJECT",
    local: "MCP_SOURCE_LOCAL",
    plugin: "PLUGINS",
  };

  const SOURCE_ORDER = Object.keys(SOURCE_LABELS);
</script>

<script lang="ts">
  import ArrowLeft from "@lucide/svelte/icons/arrow-left";
  import CircleFadingArrowUp from "@lucide/svelte/icons/circle-fading-arrow-up";
  import FolderOpen from "@lucide/svelte/icons/folder-open";
  import KeyRound from "@lucide/svelte/icons/key-round";
  import MessageSquareText from "@lucide/svelte/icons/message-square-text";
  import Plus from "@lucide/svelte/icons/plus";
  import ExternalLink from "@lucide/svelte/icons/external-link";
  import RotateCw from "@lucide/svelte/icons/rotate-cw";
  import Search from "@lucide/svelte/icons/search";
  import { openFilePreview } from "$lib/app/filePreview";
  import { navigation } from "$lib/app/navigation.svelte";
  import { inPane } from "$lib/screens/chat/paneSurface";
  import PaneHeader from "$lib/screens/chat/PaneHeader.svelte";
  import ProjectSelector from "$lib/screens/chat/ProjectSelector.svelte";
  import { AUTH_KINDS, emptyAuth, type AuthInput } from "$lib/data/auth";
  import { compareText, formatDecimal, formatSeconds, joined, SEPARATOR } from "$lib/data/format";
  import { holdRefresh } from "$lib/data/inflight";
  import { fileNameOf } from "$lib/data/paths";
  import { sessionLabelOf } from "$lib/data/models";
  import { serverSettings } from "$lib/data/serverSettings.svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { matchesLabel } from "$lib/data/textMatch";
  import { formatDateShort, parseIsoMillis } from "$lib/data/time";
  import { untrack } from "svelte";
  import { pluginUpdates } from "$lib/data/pluginUpdates.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { pinnedProfile, profileKey, type Profile } from "$lib/services/backend.svelte";
  import { createHttp } from "$lib/services/http";
  import { isTouch, openExternal } from "$lib/platform";
  import { useRefreshTick } from "$lib/platform/useRefreshTick.svelte";
  import PreferenceRow from "$lib/ui/PreferenceRow.svelte";
  import SignInDialog from "./SignInDialog.svelte";
  import {
    createClaudeApi,
    CUSTOM_KINDS,
    CUSTOM_SCOPES,
    pluginKey,
    type ActionResult,
    type CatalogPlugin,
    type ChatMod,
    type ConnectorHandoff,
    type Customization,
    type CustomizationDraft,
    type CustomKind,
    type CustomScope,
    type Hook,
    type Marketplace,
    type McpServer,
    type Plugin,
    type PluginChange,
    type PluginNeed,
    type PluginReview,
    type PluginUpdate,
    type Skill,
  } from "$lib/services/claudeApi";
  import { tabs } from "$lib/screens/chat/tabs.svelte";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import AuthFields from "$lib/ui/AuthFields.svelte";
  import { hscrollbar, SCROLL_ROW_CLASS } from "$lib/ui/scrollbar";
  import Button from "$lib/ui/Button.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import CodeBlock from "$lib/ui/CodeBlock.svelte";
  import ConnectionError from "$lib/ui/ConnectionError.svelte";
  import ServerUnavailable from "$lib/ui/ServerUnavailable.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import PullToRefresh from "$lib/ui/PullToRefresh.svelte";
  import CompactDialog, { DIALOG_STATE_CLASS } from "$lib/ui/CompactDialog.svelte";
  import CompactSwitch from "$lib/ui/CompactSwitch.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import EmptyState, { NO_RESULTS_ICON } from "$lib/ui/EmptyState.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import FactList from "$lib/ui/FactList.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import ListRow from "$lib/ui/ListRow.svelte";
  import CardPanel from "$lib/ui/CardPanel.svelte";
  import ScrollCard from "$lib/ui/ScrollCard.svelte";
  import SelectChip from "$lib/ui/SelectChip.svelte";
  import ServedIconTile from "$lib/ui/ServedIconTile.svelte";
  import ClaudeCard, { TAG_CLASS, type CardProgress } from "./ClaudeCard.svelte";
  import { recallClaude, rememberClaude, type ClaudeListing } from "./claudeMemory";
  import PathPickerDialog from "$lib/ui/PathPickerDialog.svelte";
  import RenameDialog from "$lib/ui/RenameDialog.svelte";
  import SearchBar from "$lib/ui/SearchBar.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";
  import Pressable from "$lib/ui/Pressable.svelte";
  import SettingsGroup from "$lib/ui/SettingsGroup.svelte";
  import { floatNotice } from "$lib/ui/floatNotice.svelte";
  import StatusDot from "$lib/ui/StatusDot.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import { cssLength, PAGE_INSET, rem } from "$lib/ui/rem";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import CustomizationDialog, { CUSTOM_TEXTS } from "./CustomizationDialog.svelte";
  import { modAreas, modCommands } from "./modAreas";
  import PluginOptionsDialog from "./PluginOptionsDialog.svelte";
  import PluginReloadDialog from "./PluginReloadDialog.svelte";
  import { componentLabel, componentTone, incidentLabel, indicatorLabel, indicatorTone } from "./serviceStatus";

  interface Props {
    kind: ClaudeKind;
    onClose: () => void;
    embedded?: boolean;
    query?: string;
  }

  type CatalogSource = { kind: "all" } | { kind: "market"; name: string } | { kind: "chats" };
  type CatalogEntry = CatalogPlugin & { marketplace: string };
  type PluginFilter = { kind: "all" } | { kind: "mods" } | { kind: "market"; name: string };

  const { kind, onClose, embedded = false, query = "" }: Props = $props();

  const compact = inPane();

  const SKILL_FILE = "SKILL.md";
  const HOOK_COMMAND = "command";
  const HOOK_MCP_TOOL = "mcp_tool";
  const TRANSPORTS = ["stdio", "http", "sse"];
  const CARD_REM = 18;
  const PANEL_REM = 22.5;
  const FILTER_ROW_CLASS = `${SCROLL_ROW_CLASS} flex min-h-8 min-w-0 items-center gap-1.5`;

  const chat = $derived(tabs.state);

  const own = pinnedProfile();
  const profile = $derived(own());
  const claudeApi = createClaudeApi(createHttp(own), own);

  let listing = $state.raw<ClaudeListing>({});
  const extensions = $derived(listing.extensions ?? null);
  const skills = $derived(listing.skills ?? null);
  const mcpServers = $derived(listing.mcpServers ?? null);
  const hooks = $derived(listing.hooks ?? null);
  const memories = $derived(listing.memories ?? null);
  const customs = $derived(listing.customs ?? null);
  const service = $derived(listing.service ?? null);
  let loaded = $state(false);
  let shownFolder: string | null = null;
  let refreshing = $state(false);
  let busy = $state(false);
  let dialogBusy = $state<string | null>(null);
  let actionError = $state<string | null>(null);
  let installOutput = $state<{ printed: string | null; notes: string[] } | null>(null);
  let reloadHeld = $state(false);

  let project = $state<string | null>(null);
  let ownQuery = $state("");
  let searching = $state(false);
  let skillSheet = $state<Skill | null>(null);
  let skillFiles = $state<string[] | null>(null);
  let hookSheet = $state<Hook | null>(null);
  let customSheet = $state<Customization | null>(null);
  let customFilter = $state<string | null>(null);
  let editing = $state.raw<{ item: Customization | null } | null>(null);
  let editBusy = $state(false);
  let editError = $state<string | null>(null);
  let confirmCustomDelete = $state<Customization | null>(null);
  let styleBusy = $state(false);

  let pluginMenu = $state<Plugin | null>(null);
  let pluginReview = $state<PluginReview | null>(null);
  let optionsFor = $state<Plugin | null>(null);
  let localCandidate = $state<ChatMod | null>(null);
  let pickingFolder = $state(false);
  let confirmUninstall = $state<Plugin | null>(null);
  let marketMenu = $state<Marketplace | null>(null);
  let confirmMarketRemove = $state<Marketplace | null>(null);
  let addingMarket = $state(false);
  let catalogSource = $state.raw<CatalogSource | null>(null);
  let catalog = $state<CatalogEntry[] | null>(null);
  let catalogLoading = $state(false);
  let catalogQuery = $state("");
  let marketPicker = $state(false);
  let updatingMarkets = $state(false);
  let installCandidate = $state<CatalogEntry | null>(null);
  let mcpMenu = $state<McpServer | null>(null);
  let confirmMcpRemove = $state<McpServer | null>(null);
  let addingMcp = $state(false);
  let mcpName = $state("");
  let mcpTarget = $state("");
  let mcpTransport = $state(TRANSPORTS[0]);
  let mcpAuth = $state<AuthInput>(emptyAuth());
  let mcpEnv = $state("");
  let mcpConnector = $state(false);
  let connectorHandoff = $state.raw<ConnectorHandoff | null>(null);
  const connectorShown = $derived(mcpConnector && mcpTransport !== "stdio");
  let mcpSigning = $state(false);
  let mcpLogin = $state.raw<{ server: McpServer; url: string } | null>(null);
  let mcpSubmitting = $state(false);
  let mcpLoginError = $state<string | null>(null);
  let mcpSession = $state.raw<McpServer | null>(null);
  let mcpSignOut = $state.raw<McpServer | null>(null);
  let areaWidth = $state(0);
  let viewHeight = $state(0);

  const PANEL_KINDS: ClaudeKind[] = ["plugins", "skills", "mcp", "hooks", "marketplaces", ...CUSTOM_KINDS];
  const FILTER_KINDS: ClaudeKind[] = ["plugins", "mcp", "hooks", ...CUSTOM_KINDS];
  const FOLDER_KINDS: ClaudeKind[] = ["skills", "mcp", "hooks"];

  const customKind = $derived(
    (CUSTOM_KINDS as readonly string[]).includes(kind) ? (kind as CustomKind) : null,
  );

  const projectScoped = $derived(kind === "memories" || customKind !== null);

  const activeProject = $derived(chat.lockedProject || project);

  const projectPath = $derived(
    chat.historyProjects.find((item) => item.projectKey === activeProject)?.path ?? chat.workingPath,
  );

  const sidePanel = $derived(
    embedded && PANEL_KINDS.includes(kind) && areaWidth >= (CARD_REM + PANEL_REM) * rem() + cssLength(PAGE_INSET),
  );

  const filterable = $derived(FILTER_KINDS.includes(kind));

  const skillKey = (skill: Skill) => `${skill.server ?? skill.plugin}/${skill.id}`;

  const customKey = (item: Customization) => `${item.source}/${item.plugin ?? ""}/${item.file ?? item.name}`;

  const customScope = (item: Customization) =>
    (CUSTOM_SCOPES as readonly string[]).includes(item.source) ? (item.source as CustomScope) : null;

  const customOrigin = (item: Customization) =>
    item.source === CUSTOM_PLUGIN
      ? joined(t(CUSTOM_SOURCE_LABELS[item.source]), item.pluginName)
      : t(CUSTOM_SOURCE_LABELS[item.source] ?? item.source);

  const customSource = (item: Customization) => {
    const scope = customScope(item);
    if (!scope || !customKind || !customs) return customOrigin(item);
    return joined(customOrigin(item), scope === "project" ? customs.project : customs.folders[customKind][scope]);
  };

  const activeStyle = $derived(serverSettings.snapshot?.outputStyle ?? null);

  const inUse = (item: Customization) => customKind === "styles" && item.name === activeStyle;

  const useStyle = async (item: Customization) => {
    styleBusy = true;
    if (!(await serverSettings.update({ output_style: item.name }))) actionError = t("CONNECTION_ERROR");
    styleBusy = false;
  };

  const panelTitle = $derived(
    kind === "plugins"
      ? pluginMenu?.name
      : kind === "skills"
        ? skillSheet?.name
        : kind === "mcp"
          ? mcpMenu?.label
          : kind === "hooks"
            ? hookSheet?.event
            : kind === "marketplaces"
              ? marketMenu?.name
              : customKind && customSheet
                ? customSheet.name
                : undefined,
  );

  const title = $derived(t(CLAUDE_TITLES[kind]));

  const listedFor = $derived(
    kind === "memories"
      ? (activeProject ?? "")
      : customKind
        ? projectPath
        : FOLDER_KINDS.includes(kind)
          ? chat.workingPath
          : "",
  );

  const slot = $derived([profile?.id, profileKey(profile), kind, listedFor].join("|"));

  const fetchListing = async (): Promise<ClaudeListing> => {
    if (kind === "plugins" || kind === "marketplaces") return { extensions: await claudeApi.extensions() };
    if (kind === "skills") return { skills: await claudeApi.skills(chat.workingPath, refreshing) };
    if (kind === "mcp") return { mcpServers: await claudeApi.mcp(chat.workingPath) };
    if (kind === "hooks") return { hooks: await claudeApi.hooks(chat.workingPath) };
    if (kind === "memories") return { memories: await claudeApi.memories(activeProject) };
    if (customKind) return { customs: await claudeApi.customizations(projectPath) };
    return { service: await claudeApi.status() };
  };

  const load = async () => {
    const asked = slot;
    const found = await fetchListing();
    if (found.extensions && profile) {
      pluginUpdates.adopt(profile, found.extensions.updates);
      pluginUpdates.adoptMarkets(profile, found.extensions.marketplaceUpdates);
    }
    if (Object.values(found).every((value) => value !== null)) rememberClaude(asked, found);
    if (asked !== slot) return;
    listing = found;
    loaded = true;
  };

  const saveCustom = async (draft: CustomizationDraft) => {
    if (!customKind) return;
    editBusy = true;
    editError = null;
    const result = await claudeApi.saveCustomization(customKind, draft, projectPath);
    editBusy = false;
    if (!result.ok) {
      editError = t(result.error === "taken" ? "CUSTOM_NAME_TAKEN" : "CONNECTION_ERROR");
      return;
    }
    editing = null;
    await load();
    const saved = customs?.[customKind].find((item) => item.source === draft.scope && item.file === result.file);
    if (customSheet && saved) customSheet = saved;
  };

  const deleteCustom = async (item: Customization) => {
    confirmCustomDelete = null;
    const scope = customScope(item);
    if (!customKind || !scope || !item.file) return;
    if (!(await claudeApi.deleteCustomization(customKind, scope, item.file, projectPath)))
      actionError = t("CONNECTION_ERROR");
    if (customSheet && customKey(customSheet) === customKey(item)) customSheet = null;
    await load();
  };

  const refresh = async () => {
    if (refreshing) return;
    refreshing = true;
    await holdRefresh(load());
    refreshing = false;
  };

  let actionRun = 0;

  const cancelAction = () => {
    actionRun += 1;
    dialogBusy = null;
    busy = false;
    void load();
  };

  const reload = async () => {
    await load();
    if (catalogSource) catalog = await catalogOf(catalogSource);
    pluginMenu = pluginMenu
      ? (extensions?.plugins.find(
          (item) => item.name === pluginMenu?.name && item.marketplace === pluginMenu?.marketplace,
        ) ?? null)
      : null;
    const shownMcp = mcpMenu;
    mcpMenu = shownMcp ? (mcpServers?.find((item) => mcpKey(item) === mcpKey(shownMcp)) ?? null) : null;
    marketMenu = marketMenu ? (extensions?.marketplaces.find((item) => item.name === marketMenu?.name) ?? null) : null;
  };

  const updates = $derived(pluginUpdates.of(profile));
  const marketUpdates = $derived(pluginUpdates.marketsOf(profile));
  const finished = $derived(pluginUpdates.finishedOf(profile));

  const updateOf = (plugin: Plugin) => updates[pluginKey(plugin)] ?? null;

  const marketUpdateOf = (market: Marketplace) => marketUpdates[market.name] ?? null;

  const pending = (state: PluginUpdate | null) => state?.status === "queued" || state?.status === "updating";

  const pendingOf = (plugin: Plugin) => pending(updateOf(plugin));

  const updateLabel = (state: PluginUpdate | null) => (pending(state) ? "PLUGIN_UPDATING" : "UPDATE_ACTION");

  const progressOf = (state: PluginUpdate | null): CardProgress | null =>
    state && {
      label: t(pending(state) ? "PLUGIN_UPDATING" : "PLUGIN_UPDATE_FAILED"),
      loading: pending(state),
      tone: pending(state) ? "bg-faint" : "bg-red",
    };

  const queueUpdate = async (plugin: Plugin) => {
    const result = await claudeApi.pluginAction("update", pluginKey(plugin));
    if (!result.ok) actionError = result.message || t("CONNECTION_ERROR");
    else if (result.updates && profile) pluginUpdates.adopt(profile, result.updates);
  };

  let followed = untrack(() => finished.count);

  $effect(() => {
    const { count } = finished;
    untrack(() => {
      if (pluginUpdates.takeHeld(profile)) reloadHeld = true;
      if (count === followed) return;
      followed = count;
      if (kind === "plugins") void reload();
      const batch = updatingAll;
      if (!batch || !finished.last.every((item) => batch.has(item.plugin))) return;
      updatingAll = null;
      if (finished.last.every((item) => item.ok && !item.changed)) floatNotice.tell(t("PLUGINS_UP_TO_DATE"));
    });
  });

  const runAction = async (action: () => Promise<ActionResult | PluginChange>) => {
    const run = ++actionRun;
    busy = true;
    const result = await action();
    if (run !== actionRun) return;
    const printed = "printed" in result ? result.printed : null;
    if (!result.ok) actionError = [result.message, printed].filter(Boolean).join("\n\n") || t("CONNECTION_ERROR");
    else {
      if ("held" in result && result.held) reloadHeld = true;
      const notes = "notes" in result ? result.notes : [];
      installOutput = printed || notes.length ? { printed, notes } : null;
    }
    await reload();
    dialogBusy = null;
    busy = false;
  };

  const updateMarkets = async (names: string[], report: boolean) => {
    if (updatingMarkets || !names.length) return;
    updatingMarkets = true;
    let failed: string | null = null;
    for (const name of names) {
      if (!report && busy) break;
      const result = await claudeApi.marketplaceAction("update", name);
      if (!result.ok) failed ??= result.message || t("CONNECTION_ERROR");
    }
    if (report && failed) actionError = failed;
    await reload();
    updatingMarkets = false;
  };

  let updatingAll: Set<string> | null = null;

  const updateAllPlugins = async () => {
    if (updatingMarkets) return;
    updatingMarkets = true;
    const result = await claudeApi.updateAllPlugins();
    if (result.updates && profile) pluginUpdates.adopt(profile, result.updates);
    if (!result.ok) actionError = result.message || t("CONNECTION_ERROR");
    else if (!result.plugins.length) floatNotice.tell(t("PLUGINS_UP_TO_DATE"));
    else updatingAll = new Set(result.plugins);
    await reload();
    updatingMarkets = false;
  };

  const updateAllMarkets = async () => {
    if (updatingMarkets) return;
    updatingMarkets = true;
    const result = await claudeApi.updateAllMarketplaces();
    if (!result.ok) actionError = result.message || t("CONNECTION_ERROR");
    else floatNotice.tell(t("MARKETPLACES_UP_TO_DATE"));
    await reload();
    updatingMarkets = false;
  };

  const marketNames = (wanted: (market: Marketplace) => boolean) =>
    (extensions?.marketplaces ?? []).filter(wanted).map((market) => market.name);

  const marketCatalog = async (name: string): Promise<CatalogEntry[] | null> =>
    (await claudeApi.catalog(name))?.map((entry) => ({ ...entry, marketplace: name })) ?? null;

  const catalogOf = async (source: CatalogSource): Promise<CatalogEntry[] | null> => {
    if (source.kind === "market") return marketCatalog(source.name);
    if (source.kind === "chats") return [];
    const lists = await Promise.all((extensions?.marketplaces ?? []).map((market) => marketCatalog(market.name)));
    return lists.length && lists.every((list) => list === null) ? null : lists.flatMap((list) => list ?? []);
  };

  const openCatalog = async (source: CatalogSource) => {
    if (!catalogSource) catalog = null;
    catalogSource = source;
    catalogQuery = "";
    catalogLoading = true;
    const list = await catalogOf(source);
    if (catalogSource !== source) return;
    catalog = list;
    catalogLoading = false;
  };

  const browse = () => {
    void openCatalog({ kind: "all" });
    void updateMarkets(marketNames((market) => market.autoUpdate), false);
  };

  const catalogTitle = (source: CatalogSource) =>
    source.kind === "all" ? t("ALL_MARKETPLACES") : source.kind === "chats" ? t("CHAT_MODS") : source.name;

  const reviewKey = $derived(pluginMenu?.mod ? pluginKey(pluginMenu) : null);

  const chatTitle = (mod: ChatMod) => sessionLabelOf(chat.list?.sessions, mod.sessionId);

  const installLocal = (path: string) => {
    localCandidate = null;
    catalogSource = null;
    void runAction(() => claudeApi.addLocalPlugin(path));
  };

  const needle = $derived((embedded ? query : ownQuery).trim());

  const search = (open: boolean) => {
    searching = open;
    if (!open) ownQuery = "";
  };

  const matches = (...fields: (string | null | undefined)[]) =>
    !needle || fields.some((field) => matchesLabel(field, needle));

  let pluginFilter = $state.raw<PluginFilter>({ kind: "all" });

  const pluginMatches = (plugin: Plugin, filter: PluginFilter) =>
    filter.kind === "all" ||
    (filter.kind === "mods" ? plugin.mod : !plugin.local && plugin.marketplace === filter.name);

  const pluginFilters = $derived.by((): { filter: PluginFilter; label: string; count: number }[] => {
    const list = extensions?.plugins ?? [];
    const markets = [
      ...new Set(list.flatMap((plugin) => (!plugin.local && plugin.marketplace ? [plugin.marketplace] : []))),
    ];
    const entries: { filter: PluginFilter; label: string; count: number }[] = [
      { filter: { kind: "all" }, label: t("ALL"), count: list.length },
      { filter: { kind: "mods" }, label: t("MODS"), count: list.filter((plugin) => plugin.mod).length },
      ...markets.map((name) => {
        const filter: PluginFilter = { kind: "market", name };
        return { filter, label: name, count: list.filter((plugin) => pluginMatches(plugin, filter)).length };
      }),
    ];
    return entries.filter((item) => item.filter.kind === "all" || item.count > 0);
  });

  const needLabel = (need: PluginNeed) => (need.optional ? t("PLUGIN_OPTIONAL_NEED", need.id) : need.id);

  const requiredBy = (plugin: Plugin) =>
    (extensions?.plugins ?? [])
      .filter((other) => other.requires.some((need) => need.id === pluginKey(plugin)))
      .map(pluginKey);

  const sameFilter = (a: PluginFilter, b: PluginFilter) =>
    a.kind === b.kind && (a.kind !== "market" || (b.kind === "market" && a.name === b.name));

  const filteredPlugins = $derived(
    (extensions?.plugins ?? []).filter(
      (plugin) => pluginMatches(plugin, pluginFilter) && matches(plugin.name, plugin.description, plugin.marketplace),
    ),
  );

  const filteredSkills = $derived(
    (skills ?? []).filter((skill) => matches(skill.name, skill.description, skill.pluginName)),
  );

  let mcpFilter = $state<string | null>(null);

  const mcpKey = (server: McpServer) => `${server.source}/${server.name}`;

  const sourceLabel = (source: string) => (SOURCE_LABELS[source] ? t(SOURCE_LABELS[source]) : source);

  const mcpSignInShown = (server: McpServer) => server.oauth && server.enabled;

  const mcpProblem = (server: McpServer) => (mcpSignInShown(server) && !server.signedIn ? t("MCP_SIGN_IN_NEEDED") : null);

  const beginMcpLogin = async (server: McpServer) => {
    mcpSigning = true;
    const started = await claudeApi.mcpLogin(server.name, chat.workingPath);
    mcpSigning = false;
    if (!started.ok) {
      actionError = started.message || t("CONNECTION_ERROR");
      return;
    }
    if (!started.url) {
      await reload();
      return;
    }
    const current = { server, url: started.url };
    mcpLoginError = null;
    mcpLogin = current;
    const signedIn = await claudeApi.mcpLoginWait(server.name, chat.workingPath);
    if (!signedIn || mcpLogin !== current) return;
    mcpLogin = null;
    await reload();
  };

  const submitMcpLogin = async (address: string) => {
    const current = mcpLogin;
    if (!current) return;
    mcpSubmitting = true;
    mcpLoginError = null;
    const result = await claudeApi.mcpLoginCallback(current.server.name, address);
    mcpSubmitting = false;
    if (mcpLogin !== current) return;
    if (!result.ok) {
      mcpLoginError = result.message || t("CONNECTION_ERROR");
      return;
    }
    mcpLogin = null;
    await reload();
  };

  const cancelMcpLogin = () => {
    const current = mcpLogin;
    mcpLogin = null;
    if (current) void claudeApi.mcpLoginCancel(current.server.name).then(reload);
  };

  const signOutMcp = async (server: McpServer) => {
    mcpSigning = true;
    await runAction(() => claudeApi.mcpSignOut(server.name, chat.workingPath));
    mcpSigning = false;
  };

  const sourceRank = (source: string) => {
    const rank = SOURCE_ORDER.indexOf(source);
    return rank < 0 ? SOURCE_ORDER.length : rank;
  };

  const mcpFilters = $derived.by((): { source: string | null; label: string; count: number }[] => {
    const list = mcpServers ?? [];
    const sources = [...new Set(list.map((server) => server.source))].sort((a, b) => sourceRank(a) - sourceRank(b));
    return [
      { source: null, label: t("ALL"), count: list.length },
      ...sources.map((source) => ({
        source,
        label: sourceLabel(source),
        count: list.filter((server) => server.source === source).length,
      })),
    ];
  });

  const filteredMcp = $derived(
    (mcpServers ?? []).filter(
      (server) =>
        (mcpFilter === null || server.source === mcpFilter) && matches(server.label, server.name, server.detail),
    ),
  );

  let hookFilter = $state<string | null>(null);

  const hookKey = (hook: Hook) =>
    [hook.source, hook.plugin, hook.event, hook.matcher, hook.condition, hook.run].join("\n");

  const hookOrigin = (hook: Hook) => hook.pluginName ?? sourceLabel(hook.source);

  const sortedHooks = $derived((hooks ?? []).toSorted((a, b) => compareText(a.event, b.event)));

  const hookFilters = $derived.by((): { event: string | null; label: string; count: number }[] => {
    const events = [...new Set(sortedHooks.map((hook) => hook.event))];
    return [
      { event: null, label: t("ALL"), count: sortedHooks.length },
      ...events.map((event) => ({
        event,
        label: event,
        count: sortedHooks.filter((hook) => hook.event === event).length,
      })),
    ];
  });

  const filteredHooks = $derived(
    sortedHooks.filter(
      (hook) =>
        (hookFilter === null || hook.event === hookFilter) &&
        matches(hook.event, hook.matcher, hook.condition, hook.run, hookOrigin(hook)),
    ),
  );

  const filteredMarkets = $derived(
    (extensions?.marketplaces ?? []).filter((market) => matches(market.name, market.repo)),
  );
  const catalogMatches = (entry: { name: string; description: string | null }) => {
    const query = catalogQuery.trim();
    return !query || matchesLabel(entry.name, query) || matchesLabel(entry.description, query);
  };

  const filteredCatalog = $derived((catalog ?? []).filter(catalogMatches));

  const filteredChatMods = $derived((extensions?.chatMods ?? []).filter(catalogMatches));

  const memoryList = $derived(
    [...(memories?.global ?? []), ...(memories?.project ?? [])].filter((memory) =>
      matches(memory.name, memory.description),
    ),
  );

  const customList = $derived(customKind ? (customs?.[customKind] ?? []) : []);

  const customFilters = $derived.by((): { source: string | null; label: string; count: number }[] => [
    { source: null, label: t("ALL"), count: customList.length },
    ...CUSTOM_SOURCES.map((source) => ({
      source,
      label: t(CUSTOM_FILTER_LABELS[source]),
      count: customList.filter((item) => item.source === source).length,
    })).filter((item) => item.count > 0),
  ]);

  const filteredCustoms = $derived(
    customList.filter(
      (item) =>
        (customFilter === null || item.source === customFilter) &&
        matches(item.name, item.description, item.pluginName),
    ),
  );

  const filtering = $derived(
    !!needle ||
      (kind === "plugins" && pluginFilter.kind !== "all") ||
      (kind === "mcp" && mcpFilter !== null) ||
      (kind === "hooks" && hookFilter !== null) ||
      (customKind !== null && customFilter !== null),
  );

  const failed = $derived(
    loaded &&
      (kind === "plugins" || kind === "marketplaces"
        ? extensions === null
        : kind === "skills"
          ? skills === null
          : kind === "mcp"
            ? mcpServers === null
            : kind === "hooks"
              ? hooks === null
              : kind === "memories"
                ? memories === null
                : customKind
                  ? customs === null
                  : service === null),
  );

  const shownCount = $derived(
    kind === "plugins"
      ? filteredPlugins.length
      : kind === "skills"
        ? filteredSkills.length
        : kind === "mcp"
          ? filteredMcp.length
          : kind === "hooks"
            ? filteredHooks.length
            : kind === "marketplaces"
              ? filteredMarkets.length
              : customKind
                ? filteredCustoms.length
                : memoryList.length,
  );

  $effect(() => {
    if (!sidePanel || !loaded) return;
    if (kind === "plugins") {
      const current = pluginMenu;
      if (!current || !filteredPlugins.some((plugin) => pluginKey(plugin) === pluginKey(current)))
        pluginMenu = filteredPlugins[0] ?? null;
    } else if (kind === "skills") {
      const current = skillSheet;
      if (!current || !filteredSkills.some((skill) => skillKey(skill) === skillKey(current)))
        skillSheet = filteredSkills[0] ?? null;
    } else if (kind === "mcp") {
      const current = mcpMenu;
      if (!current || !filteredMcp.some((server) => mcpKey(server) === mcpKey(current))) mcpMenu = filteredMcp[0] ?? null;
    } else if (kind === "hooks") {
      const current = hookSheet;
      if (!current || !filteredHooks.some((hook) => hookKey(hook) === hookKey(current)))
        hookSheet = filteredHooks[0] ?? null;
    } else if (kind === "marketplaces") {
      const current = marketMenu;
      if (!current || !filteredMarkets.some((market) => market.name === current.name))
        marketMenu = filteredMarkets[0] ?? null;
    } else if (customKind) {
      const current = customSheet;
      const listed = current && filteredCustoms.find((item) => customKey(item) === customKey(current));
      customSheet = listed ?? filteredCustoms[0] ?? null;
    }
  });

  let sideShown = false;

  $effect(() => {
    const shown = sidePanel;
    if (sideShown && !shown) {
      pluginMenu = null;
      skillSheet = null;
      mcpMenu = null;
      hookSheet = null;
      marketMenu = null;
      customSheet = null;
    }
    sideShown = shown;
  });

  const scopeLabel = (scope: string) => (scope === "global" ? t("MEMORY_GLOBAL") : t("MEMORIES"));

  const memoryKey = (name: string) =>
    name
      .replace(/^\.\//, "")
      .split(/[?#]/)[0]
      .replace(/\.md$/i, "")
      .replaceAll("_", "-")
      .toLowerCase();

  const memoryLink = (href: string) => {
    if (/^[a-z][a-z0-9+.-]*:/i.test(href)) return null;
    let wanted = href;
    try {
      wanted = decodeURIComponent(href);
    } catch {
      wanted = href;
    }
    const key = memoryKey(wanted);
    const linked = [...(memories?.global ?? []), ...(memories?.project ?? [])].find((memory) => memoryKey(memory.name) === key);
    return linked ? () => openMemory(linked.scope, linked.name) : null;
  };

  const openMemory = (scope: string, name: string) => {
    const owner = scope === "global" ? null : activeProject;
    openFilePreview({
      url: claudeApi.memoryUrl(scope, owner, name),
      name,
      onDelete: () => void claudeApi.deleteMemory(scope, owner, name).then(load),
      links: { resolve: memoryLink, wiki: true },
    });
  };

  const openSkillFile = (skill: Skill, file: string, name: string) => {
    const url = skill.server
      ? claudeApi.mcpSkillFileUrl(skill.server, `${skill.root}${file}`, chat.workingPath)
      : claudeApi.skillFileUrl(skill.plugin, skill.id, file);
    openFilePreview({ url, name, onDelete: null });
  };

  $effect(() => {
    if (kind === "styles") serverSettings.ensure();
  });

  $effect(() => {
    if (projectScoped && project === null) project = chat.contextProject;
  });

  $effect(() => {
    const saved = recallClaude(slot);
    const folder = listedFor;
    untrack(() => {
      if (saved || shownFolder !== "") {
        listing = saved ?? {};
        loaded = saved !== undefined;
      }
      shownFolder = folder;
      void load();
    });
  });

  useRefreshTick(() => {
    if (kind === "status") void refresh();
  });

  $effect(() => {
    const skill = skillSheet;
    skillFiles = null;
    if (skill?.server) skillFiles = [SKILL_FILE, ...(skill.files ?? []).filter((file) => file !== SKILL_FILE)];
    else if (skill) void claudeApi.skillFiles(skill.plugin, skill.id).then((files) => (skillFiles = files));
  });

  $effect(() => {
    const key = reviewKey;
    pluginReview = null;
    if (!key) return;
    void claudeApi.pluginReview(key).then((review) => {
      if (key !== reviewKey) return;
      pluginReview = review ?? { hooks: [], calls: [], commands: [], errors: [t("CONNECTION_ERROR")] };
    });
  });
</script>

{#snippet stateDot(enabled: boolean)}
  <span class="ml-3 inline-flex">
    <StatusDot class={enabled ? "bg-green" : "bg-faint"} box={16} />
  </span>
{/snippet}

<div class="flex min-h-0 flex-1 flex-col">
  {#if embedded}
    {#if kind !== "status"}
      <div class="flex shrink-0 items-center gap-1.5 px-(--page-inset) pb-3">
        {@render filters()}
        <div class="flex-1"></div>
        <div class="flex shrink-0 items-center">{@render headerActions()}</div>
      </div>
    {/if}
  {:else if compact}
    <PaneHeader {title} onBack={onClose} actions={headerActions} />
  {:else}
    <AppTopBar {title}>
      {#snippet navigationIcon()}
        <TooltipIconButton label={t("BACK")} onclick={onClose}>
          <ArrowLeft />
        </TooltipIconButton>
      {/snippet}
      {#snippet actions()}
        {@render headerActions()}
      {/snippet}
    </AppTopBar>
  {/if}

  {#snippet filters()}
    {#if filterable}
      <div {@attach hscrollbar({ wheel: true })} class={FILTER_ROW_CLASS}>
        {#if kind === "plugins"}
          {#each pluginFilters as item (item.label)}
            <SelectChip
              label={item.label}
              count={loaded ? item.count : null}
              selected={sameFilter(item.filter, pluginFilter)}
              onclick={() => (pluginFilter = item.filter)}
            />
          {/each}
        {:else if kind === "mcp"}
          {#each mcpFilters as item (item.source ?? "")}
            <SelectChip
              label={item.label}
              count={loaded ? item.count : null}
              selected={item.source === mcpFilter}
              onclick={() => (mcpFilter = item.source)}
            />
          {/each}
        {:else if kind === "hooks"}
          {#each hookFilters as item (item.event ?? "")}
            <SelectChip
              label={item.label}
              count={loaded ? item.count : null}
              selected={item.event === hookFilter}
              onclick={() => (hookFilter = item.event)}
            />
          {/each}
        {:else if customKind}
          {#each customFilters as item (item.source ?? "")}
            <SelectChip
              label={item.label}
              count={loaded ? item.count : null}
              selected={item.source === customFilter}
              onclick={() => (customFilter = item.source)}
            />
          {/each}
        {/if}
      </div>
    {/if}
  {/snippet}

  {#snippet searchAction()}
    {#if !embedded}
      <TooltipIconButton label={t("SEARCH")} active={searching} onclick={() => search(!searching)}>
        <Search />
      </TooltipIconButton>
    {/if}
  {/snippet}

  {#snippet headerActions()}
    {#if kind !== "status" && kind !== "mcp"}
      {@render searchAction()}
    {/if}
    {#if kind === "plugins" || kind === "marketplaces"}
      <TooltipIconButton
        label={t("UPDATE_ALL")}
        needsServer
        enabled={!updatingMarkets}
        onclick={() => void (kind === "plugins" ? updateAllPlugins() : updateAllMarkets())}
      >
        <CircleFadingArrowUp />
      </TooltipIconButton>
    {/if}
    {#if kind === "plugins"}
      <TooltipIconButton label={t("INSTALL")} onclick={browse}>
        <Plus />
      </TooltipIconButton>
    {:else if kind === "marketplaces"}
      <TooltipIconButton label={t("ADD")} onclick={() => (addingMarket = true)}>
        <Plus />
      </TooltipIconButton>
    {:else if kind === "mcp"}
      <TooltipIconButton label={t("MCP_MANAGE_CLAUDEAI")} onclick={() => openExternal(CLAUDEAI_CONNECTORS)}>
        <ExternalLink />
      </TooltipIconButton>
      {@render searchAction()}
      <TooltipIconButton
        label={t("ADD")}
        onclick={() => {
          mcpName = "";
          mcpTarget = "";
          mcpTransport = TRANSPORTS[0];
          mcpAuth = emptyAuth();
          mcpEnv = "";
          mcpConnector = false;
          addingMcp = true;
        }}
      >
        <Plus />
      </TooltipIconButton>
    {:else if customKind}
      <TooltipIconButton
        label={t(CUSTOM_TEXTS[customKind].create)}
        enabled={!!customs}
        onclick={() => {
          editError = null;
          editing = { item: null };
        }}
      >
        <Plus />
      </TooltipIconButton>
    {:else if kind === "status"}
      <TooltipIconButton label={t("STATUS_OPEN_PAGE")} onclick={() => openExternal(STATUS_PAGE)}>
        <ExternalLink />
      </TooltipIconButton>
    {/if}
    {#if kind === "status" && !isTouch}
      <TooltipIconButton
        label={t("REFRESH")}
        shortcut="window.refresh"
        onclick={() => void refresh()}
      >
        <RotateCw />
      </TooltipIconButton>
    {/if}
  {/snippet}

  {#if projectScoped && chat.historyProjects.length}
    <div class="px-(--page-inset) pb-3 {embedded ? 'max-w-md' : ''}">
      <ProjectSelector
        projects={chat.historyProjects}
        selected={activeProject}
        allowAll={false}
        loading={chat.historyLoading}
        owner={chat}
        onSelect={(key) => {
          project = key;
          customFilter = null;
        }}
      />
    </div>
  {/if}

  {#if searching && !embedded && kind !== "status"}
    <div class="px-(--page-inset) pb-2">
      <SearchBar
        value={ownQuery}
        oninput={(value) => (ownQuery = value)}
        placeholder={t("SEARCH")}
        autofocus
        onClose={() => search(false)}
      />
    </div>
  {/if}

  {#if !embedded && filterable}
    <div class="px-(--page-inset) pb-3">
      {@render filters()}
    </div>
  {/if}

  {#if serverStatus.unavailable}
    <ServerUnavailable class="min-h-0 flex-1" />
  {:else if !loaded}
    <CenteredProgress class="flex-1" />
  {:else if failed}
    <ConnectionError class="min-h-0 flex-1" />
  {:else if kind !== "status" && !shownCount}
    <EmptyState
      icon={filtering ? NO_RESULTS_ICON : CLAUDE_ICONS[kind]}
      text={t(filtering ? "NO_RESULTS" : CLAUDE_EMPTY[kind])}
      class="min-h-0 flex-1"
    />
  {:else if kind !== "status"}
    <div bind:clientHeight={viewHeight} class="flex min-h-0 flex-1 flex-col">
    <PullToRefresh {refreshing} onRefresh={null} memory={memoryOf(kind, profile)}>
      <div class="px-(--page-inset) pb-(--page-inset)">
      <div bind:clientWidth={areaWidth} class="flex items-start gap-(--page-inset)">
        <div class="min-w-0 flex-1">
          <div
            class="grid content-start gap-2"
            style="grid-template-columns: repeat(auto-fill, minmax(min({CARD_REM}rem, 100%), 1fr))"
          >
            {#if kind === "plugins"}
              {#each filteredPlugins as plugin (pluginKey(plugin))}
                <ClaudeCard
                  title={plugin.name}
                  tag={plugin.needsCli ? t("PLUGIN_NOT_LOADED") : plugin.latest ? t("UPDATE_TAG") : plugin.mod ? t("MOD") : null}
                  enabled={plugin.enabled}
                  progress={progressOf(updateOf(plugin))}
                  source={joined(plugin.local ? t("PLUGIN_LOCAL") : plugin.marketplace, plugin.version, plugin.scope)}
                  description={plugin.description}
                  selected={sidePanel && !!pluginMenu && pluginKey(pluginMenu) === pluginKey(plugin)}
                  onclick={() => (pluginMenu = plugin)}
                >
                  {#snippet leading()}
                    {@render pluginIcon(plugin)}
                  {/snippet}
                </ClaudeCard>
              {/each}
            {:else if kind === "skills"}
              {#each filteredSkills as skill (skillKey(skill))}
                <ClaudeCard
                  title={skill.name}
                  enabled={skill.enabled}
                  source={skill.server ? joined(t("MCP"), skill.pluginName) : skill.pluginName}
                  description={skill.description}
                  selected={sidePanel && !!skillSheet && skillKey(skillSheet) === skillKey(skill)}
                  onclick={() => (skillSheet = skill)}
                />
              {/each}
            {:else if kind === "mcp"}
              {#each filteredMcp as server (mcpKey(server))}
                <ClaudeCard
                  title={server.label}
                  tag={mcpProblem(server)}
                  enabled={server.enabled}
                  source={joined(sourceLabel(server.source), server.type)}
                  description={server.detail}
                  selected={sidePanel && !!mcpMenu && mcpKey(mcpMenu) === mcpKey(server)}
                  onclick={() => (mcpMenu = server)}
                >
                  {#snippet leading()}
                    {@render mcpIcon(server)}
                  {/snippet}
                </ClaudeCard>
              {/each}
            {:else if kind === "hooks"}
              {#each filteredHooks as hook}
                <ClaudeCard
                  title={hook.event}
                  source={joined(hookOrigin(hook), hook.condition ?? hook.matcher)}
                  description={hook.run}
                  selected={sidePanel && !!hookSheet && hookKey(hookSheet) === hookKey(hook)}
                  onclick={() => (hookSheet = hook)}
                />
              {/each}
            {:else if kind === "marketplaces"}
              {#each filteredMarkets as market (market.name)}
                <ClaudeCard
                  title={market.name}
                  enabled
                  progress={progressOf(marketUpdateOf(market))}
                  source={market.repo}
                  selected={sidePanel && marketMenu?.name === market.name}
                  onclick={() => (marketMenu = market)}
                />
              {/each}
            {:else if customKind}
              {#each filteredCustoms as item (customKey(item))}
                <ClaudeCard
                  title={item.name}
                  tag={inUse(item) ? t("STYLE_IN_USE") : null}
                  source={customSource(item)}
                  description={item.description}
                  selected={sidePanel && !!customSheet && customKey(customSheet) === customKey(item)}
                  onclick={() => (customSheet = item)}
                />
              {/each}
            {:else}
              {#each memoryList as memory (`${memory.scope}/${memory.name}`)}
                <ClaudeCard
                  title={memory.name}
                  tag={memory.limit && t("MEMORY_TOO_LONG")}
                  source={scopeLabel(memory.scope)}
                  description={memory.limit
                    ? t("MEMORY_TOO_LONG_HINT", memory.limit.lines, formatDecimal(memory.limit.characters, 0))
                    : memory.description}
                  onclick={() => openMemory(memory.scope, memory.name)}
                />
              {/each}
            {/if}
          </div>
        </div>
        {#if sidePanel && panelTitle}
          <div
            class="sticky top-0 flex shrink-0"
            style="width: {PANEL_REM}rem; max-height: calc({viewHeight}px - var(--page-inset))"
          >
            <ScrollCard frame="flex-1 rounded-panel" class="scrollbar-thin">
              <div class="flex min-h-full flex-col gap-3.5 px-2.5 py-2">
                <div class="flex items-center gap-2.5">
                  {#if kind === "plugins" && pluginMenu}
                    {@render pluginIcon(pluginMenu)}
                  {:else if kind === "mcp" && mcpMenu}
                    {@render mcpIcon(mcpMenu)}
                  {/if}
                  <p class="min-w-0 truncate text-title-lg">{panelTitle}</p>
                  {#if kind === "plugins" && pluginMenu}
                    {#if pluginMenu.mod}
                      <span class={TAG_CLASS}>{t("MOD")}</span>
                    {/if}
                    <span class="ml-auto flex shrink-0">{@render pluginSwitch(pluginMenu)}</span>
                  {:else if kind === "mcp" && mcpMenu}
                    <span class="ml-auto flex shrink-0">{@render mcpSwitch(mcpMenu)}</span>
                  {:else if customSheet && inUse(customSheet)}
                    <span class={TAG_CLASS}>{t("STYLE_IN_USE")}</span>
                  {/if}
                </div>
                <div class="flex flex-1 flex-col gap-3.5 [--c-card:var(--c-hover)]">
                  {#if kind === "plugins" && pluginMenu}
                    {@render pluginBody(pluginMenu)}
                  {:else if kind === "skills" && skillSheet}
                    {@render skillBody(skillSheet)}
                  {:else if kind === "mcp" && mcpMenu}
                    {@render mcpBody(mcpMenu)}
                  {:else if kind === "hooks" && hookSheet}
                    {@render hookBody(hookSheet)}
                  {:else if kind === "marketplaces" && marketMenu}
                    {@render marketBody(marketMenu)}
                  {:else if customKind && customSheet}
                    {@render customBody(customSheet)}
                  {/if}
                </div>
              </div>
            </ScrollCard>
          </div>
        {/if}
      </div>
      </div>
    </PullToRefresh>
    </div>
  {:else}
    <PullToRefresh {refreshing} onRefresh={() => void refresh()} memory={memoryOf(kind, profile)}>
    <div class="flex min-h-full flex-col px-(--page-inset) pb-(--page-inset)">
      {#if !service || service.error !== null}
        <EmptyState icon={CLAUDE_ICONS.status} text={t("STATUS_UNKNOWN")} class="flex-1" />
      {:else}
        {const indicator = $derived(service.indicator)}
        <div class={embedded ? "grid grid-cols-[repeat(auto-fit,minmax(min(24rem,100%),1fr))] items-start gap-4" : ""}>
          <SettingsGroup label={indicatorLabel(indicator)}>
            {#snippet labelTrailing()}
              <StatusDot class={indicatorTone(indicator)} />
            {/snippet}
            {#each service.components as component (component.name)}
              <div class="flex min-h-10 items-center gap-3 px-3 py-2">
                <p class="min-w-0 flex-1 truncate text-body-md">{component.name}</p>
                <p class="text-body-sm text-on-surface-variant">{componentLabel(component.status)}</p>
                <StatusDot class={componentTone(component.status)} box={16} />
              </div>
            {/each}
          </SettingsGroup>
          <SettingsGroup label={t("STATUS_INCIDENTS")}>
            {#if !service.incidents.length}
              <p class="px-3 py-2.5 text-body-sm text-on-surface-variant">{t("STATUS_NO_INCIDENTS")}</p>
            {:else}
              {#each service.incidents as incident (incident.name)}
                {const millis = $derived(incident.updatedAt === null ? null : parseIsoMillis(incident.updatedAt))}
                <Pressable
                  enabled={!!incident.shortlink}
                  onclick={() => incident.shortlink && openExternal(incident.shortlink)}
                  class="flex w-full items-start gap-3 rounded-md px-3 py-2.5 text-left"
                >
                  <span class="flex h-5 shrink-0 items-center">
                    <StatusDot class={indicatorTone(incident.impact)} box={16} />
                  </span>
                  <div class="min-w-0 flex-1">
                    <p class="truncate text-body-md">{incident.name}</p>
                    {#if incident.latest}
                      <p class="line-clamp-4 text-body-sm text-on-surface-variant">
                        {#if incident.status}
                          <span class="text-label-md {indicatorTone(incident.impact).replace('bg-', 'text-')}">
                            {incidentLabel(incident.status)}
                          </span>
                          {SEPARATOR}
                        {/if}
                        {incident.latest}
                      </p>
                    {/if}
                    {#if millis !== null}
                      <p class="text-label-md text-on-surface-variant">{formatDateShort(millis)}</p>
                    {/if}
                  </div>
                </Pressable>
              {/each}
            {/if}
          </SettingsGroup>
        </div>
      {/if}
    </div>
    </PullToRefresh>
  {/if}
</div>

{#snippet skillBody(skill: Skill)}
  {#if !skillFiles}
    <CenteredProgress class={DIALOG_STATE_CLASS} />
  {:else}
    {const references = $derived(skillFiles.filter((file) => file !== SKILL_FILE))}
    <div>
      {#if skill.description}
        <CardPanel class="mb-2.5">
          <p class="text-body-sm text-on-surface-variant">{skill.description}</p>
        </CardPanel>
      {/if}
      <CardPanel onclick={() => openSkillFile(skill, SKILL_FILE, `${skill.server ? skill.name : skill.id} - ${SKILL_FILE}`)}>
        <p class="text-body-md">{SKILL_FILE}</p>
      </CardPanel>
      {#if references.length}
        <p class="mt-3 mb-1.5 text-label-lg text-accent">{t("REFERENCES")}</p>
        <div class="flex flex-col gap-1.5">
          {#each references as file (file)}
            <CardPanel onclick={() => openSkillFile(skill, file, fileNameOf(file))}>
              <p class="text-body-md">{fileNameOf(file)}</p>
              <p class="text-body-sm text-on-surface-variant">{file}</p>
            </CardPanel>
          {/each}
        </div>
      {/if}
    </div>
  {/if}
{/snippet}

{#if skillSheet && !sidePanel && !navigation.preview}
  {const skill = $derived(skillSheet)}
  <CompactDialog title={skill.name} onDismiss={() => (skillSheet = null)}>
    {#snippet buttons()}
      <Button onclick={() => (skillSheet = null)} variant="outlined">{t("CLOSE")}</Button>
    {/snippet}
    {@render skillBody(skill)}
  </CompactDialog>
{/if}

{#snippet customBody(item: Customization)}
  {#if item.description}
    <p class="text-body-md text-on-surface-variant">{item.description}</p>
  {/if}
  <FactList
    rows={[
      { label: t("SCOPE"), text: customOrigin(item) },
      { label: t("FILE"), text: item.path },
      {
        label: t("CODING_INSTRUCTIONS"),
        text:
          item.keepCodingInstructions === null
            ? null
            : t(item.keepCodingInstructions ? "CODING_INSTRUCTIONS_KEPT" : "CODING_INSTRUCTIONS_DROPPED"),
      },
      { label: t("MODEL"), text: item.model },
      { label: t("COMMAND_ARGUMENTS"), text: item.argumentHint },
    ].filter((fact) => fact.text)}
  />
  {const usable = $derived(customKind === "styles" && !inUse(item) && activeStyle !== null)}
  {#if usable && item.source === "project"}
    <p class="text-body-sm text-on-surface-variant">{t("STYLE_PROJECT_ONLY")}</p>
  {/if}
  {#if styleBusy}
    <LinearProgress />
  {/if}
  {#if usable || customScope(item)}
    <div class="mt-auto flex flex-col gap-2.5">
      {#if usable}
        <ActionButton text={t("STYLE_USE")} enabled={!styleBusy} onclick={() => void useStyle(item)} class="w-full" />
      {/if}
      {#if customScope(item)}
        <ActionButton
          text={t("EDIT")}
          onclick={() => {
            editError = null;
            editing = { item };
          }}
          class="w-full"
        />
        <ActionButton text={t("DELETE")} danger onclick={() => (confirmCustomDelete = item)} class="w-full" />
      {/if}
    </div>
  {/if}
{/snippet}

{#if customSheet && !sidePanel}
  {const item = $derived(customSheet)}
  <CompactDialog title={item.name} onDismiss={() => (customSheet = null)}>
    {#snippet titleTrailing()}
      {#if inUse(item)}
        <span class={TAG_CLASS}>{t("STYLE_IN_USE")}</span>
      {/if}
    {/snippet}
    {#snippet buttons()}
      <Button onclick={() => (customSheet = null)} variant="outlined">{t("CLOSE")}</Button>
    {/snippet}
    <div class="flex flex-col gap-3.5">
      {@render customBody(item)}
    </div>
  </CompactDialog>
{/if}

{#if editing && customKind && customs}
  <CustomizationDialog
    kind={customKind}
    item={editing.item}
    folders={customs.folders[customKind]}
    scopeLabels={{ user: t(CUSTOM_SOURCE_LABELS.user), project: t(CUSTOM_SOURCE_LABELS.project) }}
    busy={editBusy}
    error={editError}
    onSave={(draft) => void saveCustom(draft)}
    onDismiss={() => (editing = null)}
  />
{/if}

{#if confirmCustomDelete}
  {const item = $derived(confirmCustomDelete)}
  <ConfirmDialog
    title={t("DELETE")}
    text={t("DELETE_FILE_CONFIRM", item.name)}
    confirmLabel={t("DELETE")}
    danger
    onConfirm={() => void deleteCustom(item)}
    onDismiss={() => (confirmCustomDelete = null)}
  />
{/if}

{#snippet pluginSwitch(plugin: Plugin)}
  <CompactSwitch
    label={plugin.name}
    checked={plugin.enabled}
    enabled={!busy && !pendingOf(plugin)}
    onCheckedChange={() => {
      dialogBusy = "toggle";
      void runAction(() => claudeApi.pluginAction(plugin.enabled ? "disable" : "enable", pluginKey(plugin)));
    }}
  />
{/snippet}

{#snippet pluginIcon(plugin: Plugin)}
  <ServedIconTile url={claudeApi.pluginIconUrl(plugin)} icon={CLAUDE_ICONS.plugins} />
{/snippet}

{#snippet mcpIcon(server: McpServer)}
  <ServedIconTile url={claudeApi.mcpIconUrl(server, chat.workingPath)} icon={CLAUDE_ICONS.mcp} />
{/snippet}

{#snippet pluginBody(plugin: Plugin)}
  {#if plugin.mod && !pluginReview}
    <CenteredProgress class={DIALOG_STATE_CLASS} />
  {:else}
    {const rows = $derived([
      { label: t("MARKETPLACE"), text: plugin.local ? t("PLUGIN_LOCAL") : plugin.marketplace },
      { label: t("VERSION"), text: plugin.version ?? "" },
      { label: t("PLUGIN_REQUIRES"), text: plugin.requires.map(needLabel).join(SEPARATOR) },
      { label: t("PLUGIN_REQUIRED_BY"), text: requiredBy(plugin).join(SEPARATOR) },
      { label: t("COMMANDS"), text: pluginReview && plugin.mod ? modCommands(pluginReview).join(SEPARATOR) : "" },
      { label: t("MOD_CALLS"), text: pluginReview && plugin.mod ? joined(...modAreas(pluginReview)) : "" },
    ].filter((fact) => fact.text))}
    {#if plugin.description}
      <p class="text-body-md text-on-surface-variant">{plugin.description}</p>
    {/if}
    {#if plugin.latest}
      <p class="text-body-sm text-accent">{t("UPDATE_AVAILABLE", plugin.latest)}</p>
    {/if}
    {#if plugin.needsCli}
      <ErrorText text={t("PLUGIN_NEEDS_CLI", plugin.needsCli)} />
    {/if}
    {#if updateOf(plugin)?.status === "failed"}
      <ErrorText text={updateOf(plugin)?.message || t("PLUGIN_UPDATE_FAILED")} />
    {/if}
    <FactList {rows} />
    {#if plugin.mod && pluginReview}
      {#each pluginReview.errors as error (error)}
        <ErrorText text={error} />
      {/each}
      {#if !rows.some((fact) => fact.label === t("COMMANDS") || fact.label === t("MOD_CALLS")) && !pluginReview.errors.length}
        <p class="text-body-sm text-on-surface-variant">{t("MOD_REVIEW_EMPTY")}</p>
      {/if}
    {/if}
    {#if dialogBusy || updateOf(plugin)?.status === "updating"}
      <LinearProgress />
    {/if}
    <div class="mt-auto flex flex-col gap-2.5">
      {#if plugin.options}
        <ActionButton text={t("PLUGIN_OPTIONS")} enabled={!busy} onclick={() => (optionsFor = plugin)} class="w-full" />
      {/if}
      {#if !plugin.local}
        <ActionButton
          text={t(updateLabel(updateOf(plugin)))}
          enabled={!busy && !pendingOf(plugin)}
          onclick={() => void queueUpdate(plugin)}
          class="w-full"
        />
      {/if}
      <ActionButton
        text={t("UNINSTALL")}
        enabled={!busy && !pendingOf(plugin)}
        danger
        onclick={() => (confirmUninstall = plugin)}
        class="w-full"
      />
    </div>
  {/if}
{/snippet}

{#if pluginMenu && !sidePanel}
  {const plugin = $derived(pluginMenu)}
  <CompactDialog title={plugin.name} onDismiss={() => { cancelAction(); pluginMenu = null; }}>
    {#snippet titleLeading()}
      {@render pluginIcon(plugin)}
    {/snippet}
    {#snippet titleTrailing()}
      {@render pluginSwitch(plugin)}
    {/snippet}
    {#snippet buttons()}
      <Button onclick={() => { cancelAction(); pluginMenu = null; }} variant="outlined">{t("CLOSE")}</Button>
    {/snippet}
    <div class="flex flex-col gap-3.5">
      {@render pluginBody(plugin)}
    </div>
  </CompactDialog>
{/if}

{#if confirmUninstall}
  {const plugin = $derived(confirmUninstall)}
  <ConfirmDialog
    title={t("UNINSTALL")}
    text={t(plugin.saved ? "PLUGIN_UNINSTALL_SAVED_CONFIRM" : "DELETE_FILE_CONFIRM", plugin.name)}
    confirmLabel={t("UNINSTALL")}
    danger
    onConfirm={() => {
      const key = pluginKey(plugin);
      confirmUninstall = null;
      dialogBusy = "uninstall";
      void runAction(() => claudeApi.pluginAction("uninstall", key));
    }}
    onDismiss={() => (confirmUninstall = null)}
  />
{/if}

{#if catalogSource}
  {const source = $derived(catalogSource)}
  <CompactDialog
    title={catalogTitle(source)}
    onDismiss={() => (catalogSource = null)}
    fullHeight
    loading={source.kind !== "chats" && !catalog && catalogLoading}
  >
    {#snippet titleTrailing()}
      {#if source.kind !== "chats"}
        <TooltipIconButton
          label={t("UPDATE_ACTION")}
          enabled={!updatingMarkets}
          onclick={() =>
            void updateMarkets(source.kind === "market" ? [source.name] : marketNames(() => true), true)}
        >
          <RotateCw />
        </TooltipIconButton>
      {/if}
      <PopupMenu open={marketPicker} label={t("MARKETPLACES")} onOpenChange={(open) => (marketPicker = open)}>
        {#snippet triggerChild(props)}
          <TooltipIconButton label={t("MARKETPLACES")} {...props}>
            <Store />
          </TooltipIconButton>
        {/snippet}
        <MenuItem
          text={t("ALL_MARKETPLACES")}
          selected={source.kind === "all"}
          onclick={() => {
            marketPicker = false;
            void openCatalog({ kind: "all" });
          }}
        />
        {#each extensions?.marketplaces ?? [] as entry (entry.name)}
          <MenuItem
            text={entry.name}
            selected={source.kind === "market" && entry.name === source.name}
            onclick={() => {
              marketPicker = false;
              void openCatalog({ kind: "market", name: entry.name });
            }}
          />
        {/each}
        <MenuItem
          icon={MessageSquareText}
          text={t("CHAT_MODS")}
          selected={source.kind === "chats"}
          onclick={() => {
            marketPicker = false;
            void openCatalog({ kind: "chats" });
          }}
        />
        {#snippet footer()}
          <MenuItem
            icon={FolderOpen}
            text={t("PLUGIN_FROM_FOLDER")}
            onclick={() => {
              marketPicker = false;
              pickingFolder = true;
            }}
          />
        {/snippet}
      </PopupMenu>
    {/snippet}
    {#snippet buttons()}
      <Button onclick={() => (catalogSource = null)} variant="outlined">{t("CLOSE")}</Button>
    {/snippet}
    {#snippet header()}
      <SearchBar
        value={catalogQuery}
        oninput={(value) => (catalogQuery = value)}
        placeholder={t("SEARCH")}
      />
      {#if busy || updatingMarkets}
        <LinearProgress class="mt-2" />
      {/if}
    {/snippet}
    {#if source.kind === "chats"}
      {#each filteredChatMods as mod (mod.path)}
        <ListRow
          subtitleLines={2}
          title={mod.name + (mod.version ? ` - ${mod.version}` : "")}
          subtitle={joined(chatTitle(mod), mod.description)}
          onclick={() => (localCandidate = mod)}
        >
          {#snippet trailing()}
            {@render stateDot(mod.installed)}
          {/snippet}
        </ListRow>
      {:else}
        <EmptyState text={t(extensions?.chatMods.length ? "NO_RESULTS" : "CHAT_MODS_EMPTY")} class="h-full" />
      {/each}
    {:else if !catalog}
      <EmptyState text={t(serverStatus.unavailable ? "SERVER_UNAVAILABLE" : "CONNECTION_ERROR")} class="h-full" />
    {:else}
      {#each filteredCatalog as entry (`${entry.marketplace}/${entry.name}`)}
        <ListRow
          subtitleLines={2}
          title={entry.name + (entry.version ? ` - ${entry.version}` : "")}
          subtitle={source.kind === "all" ? joined(entry.marketplace, entry.description) : entry.description}
          onclick={() => {
            if (entry.installed) {
              pluginMenu =
                extensions?.plugins.find(
                  (item) => item.name === entry.name && item.marketplace === entry.marketplace,
                ) ?? null;
            } else {
              installCandidate = entry;
            }
          }}
        >
          {#snippet trailing()}
            {@render stateDot(entry.installed)}
          {/snippet}
        </ListRow>
      {:else}
        <EmptyState text={t("NO_RESULTS")} class="h-full" />
      {/each}
    {/if}
  </CompactDialog>
{/if}

{#if installCandidate}
  {const entry = $derived(installCandidate)}
  <CompactDialog title={entry.name} onDismiss={() => (installCandidate = null)}>
    {#snippet buttons()}
      <Button onclick={() => (installCandidate = null)} variant="outlined">{t("CANCEL")}</Button>
      <Button
        onclick={() => {
          const key = `${entry.name}@${entry.marketplace}`;
          installCandidate = null;
          void runAction(() => claudeApi.pluginAction("install", key));
        }}
       
      >
        {t("INSTALL")}
      </Button>
    {/snippet}
    <CardPanel>
      <p class="text-body-sm text-on-surface-variant">{entry.description ?? entry.name}</p>
      {#if entry.version}
        <p class="text-label-md text-accent">{t("VERSION_LABEL", entry.version)}</p>
      {/if}
    </CardPanel>
  </CompactDialog>
{/if}

{#if localCandidate}
  {const mod = $derived(localCandidate)}
  <CompactDialog title={mod.name} onDismiss={() => (localCandidate = null)}>
    {#snippet buttons()}
      <Button onclick={() => (localCandidate = null)} variant="outlined">{t("CANCEL")}</Button>
      <Button enabled={!mod.installed} onclick={() => installLocal(mod.path)}>{t("INSTALL")}</Button>
    {/snippet}
    <CardPanel>
      {#if mod.description}
        <p class="text-body-sm text-on-surface-variant">{mod.description}</p>
      {/if}
      <p class="text-body-sm wrap-anywhere text-on-surface-variant">{mod.path}</p>
      <p class="text-label-md text-accent">{mod.installed ? t("CHAT_MOD_INSTALLED") : t("CHAT_MOD_INSTALL_HINT")}</p>
    </CardPanel>
  </CompactDialog>
{/if}

{#if pickingFolder}
  <PathPickerDialog
    onConfirm={(path) => {
      pickingFolder = false;
      installLocal(path);
    }}
    onDismiss={() => (pickingFolder = false)}
  />
{/if}

{#if optionsFor}
  {const plugin = $derived(optionsFor)}
  <PluginOptionsDialog
    api={claudeApi}
    plugin={pluginKey(plugin)}
    title={plugin.name}
    onDismiss={() => (optionsFor = null)}
  />
{/if}

{#snippet marketBody(market: Marketplace)}
  {#if market.repo}
    <p class="selectable text-body-sm wrap-anywhere text-on-surface-variant">{market.repo}</p>
  {/if}
  <SwitchRow
    title={t("MARKETPLACE_AUTO_UPDATE")}
    summary={t("MARKETPLACE_AUTO_UPDATE_SUMMARY")}
    checked={market.autoUpdate}
    enabled={!busy && !pending(marketUpdateOf(market))}
    onChange={(checked) => void runAction(() => claudeApi.marketplaceAutoUpdate(market.name, checked))}
  />
  {#if dialogBusy === "update"}
    <LinearProgress />
  {/if}
  <div class="mt-auto flex flex-col gap-2.5">
    <ActionButton
      text={t(updateLabel(marketUpdateOf(market)))}
      enabled={!busy && !pending(marketUpdateOf(market))}
      onclick={() => {
        dialogBusy = "update";
        void runAction(() => claudeApi.marketplaceAction("update", market.name));
      }}
      class="w-full"
    />
    <ActionButton
      text={t("DELETE")}
      enabled={!busy && !pending(marketUpdateOf(market))}
      danger
      onclick={() => (confirmMarketRemove = market)}
      class="w-full"
    />
  </div>
{/snippet}

{#if marketMenu && !sidePanel}
  {const market = $derived(marketMenu)}
  <CompactDialog title={market.name} onDismiss={() => { cancelAction(); marketMenu = null; }}>
    {#snippet buttons()}
      <Button onclick={() => { cancelAction(); marketMenu = null; }} variant="outlined">{t("CLOSE")}</Button>
    {/snippet}
    <div class="flex flex-col gap-3.5">
      {@render marketBody(market)}
    </div>
  </CompactDialog>
{/if}

{#if confirmMarketRemove}
  {const market = $derived(confirmMarketRemove)}
  <ConfirmDialog
    title={t("DELETE")}
    text={t("MARKETPLACE_REMOVE_CONFIRM", market.name)}
    confirmLabel={t("DELETE")}
    danger
    onConfirm={() => {
      const name = market.name;
      confirmMarketRemove = null;
      marketMenu = null;
      void runAction(() => claudeApi.marketplaceAction("remove", name));
    }}
    onDismiss={() => (confirmMarketRemove = null)}
  />
{/if}

{#if addingMarket}
  <RenameDialog
    initial=""
    title={t("MARKETPLACES")}
    confirmLabel={t("ADD")}
    onConfirm={(target) => {
      addingMarket = false;
      void runAction(() => claudeApi.marketplaceAction("add", target));
    }}
    onDismiss={() => (addingMarket = false)}
  />
{/if}

{#snippet hookBody(hook: Hook)}
  <FactList
    rows={[
      { label: t("HOOK_SOURCE"), text: hookOrigin(hook) },
      { label: t("HOOK_MATCHER"), text: hook.matcher },
      { label: t("HOOK_CONDITION"), text: hook.condition },
      { label: t("HOOK_TYPE"), text: hook.type },
      { label: t("MCP_SERVER"), text: hook.server },
      { label: t("HOOK_TOOL"), text: hook.tool },
      {
        label: t("HOOK_ON_FAILURE"),
        text: hook.blocksOnFailure === null ? null : t(hook.blocksOnFailure ? "HOOK_FAILURE_BLOCKS" : "HOOK_FAILURE_CONTINUES"),
      },
      { label: t("HOOK_TIMEOUT"), text: hook.timeout === null ? null : formatSeconds(hook.timeout) },
    ].filter((fact) => fact.text)}
  />
  {#if hook.run}
    <CodeBlock code={hook.run} lang={hook.type === HOOK_COMMAND ? "bash" : hook.type === HOOK_MCP_TOOL ? "json" : null} />
  {/if}
{/snippet}

{#if hookSheet && !sidePanel}
  {const hook = $derived(hookSheet)}
  <CompactDialog title={hook.event} onDismiss={() => (hookSheet = null)}>
    {#snippet buttons()}
      <Button onclick={() => (hookSheet = null)} variant="outlined">{t("CLOSE")}</Button>
    {/snippet}
    <div class="flex flex-col gap-3.5">
      {@render hookBody(hook)}
    </div>
  </CompactDialog>
{/if}

{#snippet mcpSwitch(server: McpServer)}
  {#if server.source === MCP_USER_SOURCE}
    <CompactSwitch
      label={server.label}
      checked={server.enabled}
      enabled={!busy}
      onCheckedChange={() => {
        dialogBusy = "toggle";
        void runAction(() => claudeApi.mcpToggle(server.name, !server.enabled));
      }}
    />
  {/if}
{/snippet}

{#snippet mcpBody(server: McpServer)}
  <FactList
    rows={[
      { label: t("TRANSPORT"), text: server.type ?? "" },
      { label: t("COMMAND_OR_URL"), text: server.detail ?? "" },
    ].filter((fact) => fact.text)}
  />
  {#if mcpSignInShown(server)}
    <PreferenceRow
      icon={KeyRound}
      title={server.signedIn ? t("ACCOUNT_CONNECTED") : t("ACCOUNT_PENDING")}
      summary={t("MCP_SESSION_SHARED")}
      enabled={!busy && !mcpSigning}
      onclick={() => (server.signedIn ? (mcpSession = server) : void beginMcpLogin(server))}
    >
      {#snippet trailing()}
        <StatusDot class={server.signedIn ? "bg-green" : "bg-orange"} box={20} loading={mcpSigning} />
      {/snippet}
    </PreferenceRow>
  {/if}
  {#if dialogBusy === "toggle"}
    <LinearProgress />
  {/if}
  {#if server.source === MCP_USER_SOURCE}
    <div class="mt-auto flex flex-col gap-2.5">
      <ActionButton
        text={t("DELETE")}
        enabled={!busy}
        danger
        onclick={() => (confirmMcpRemove = server)}
        class="w-full"
      />
    </div>
  {/if}
{/snippet}

{#if mcpMenu && !sidePanel}
  {const server = $derived(mcpMenu)}
  <CompactDialog title={server.label} onDismiss={() => { cancelAction(); mcpMenu = null; }}>
    {#snippet titleLeading()}
      {@render mcpIcon(server)}
    {/snippet}
    {#snippet titleTrailing()}
      {@render mcpSwitch(server)}
    {/snippet}
    {#snippet buttons()}
      <Button onclick={() => { cancelAction(); mcpMenu = null; }} variant="outlined">{t("CLOSE")}</Button>
    {/snippet}
    <div class="flex flex-col gap-3.5">
      {@render mcpBody(server)}
    </div>
  </CompactDialog>
{/if}

{#if confirmMcpRemove}
  {const server = $derived(confirmMcpRemove)}
  <ConfirmDialog
    title={t("DELETE")}
    text={t("DELETE_FILE_CONFIRM", server.name)}
    confirmLabel={t("DELETE")}
    danger
    onConfirm={() => {
      const name = server.name;
      confirmMcpRemove = null;
      mcpMenu = null;
      void runAction(() => claudeApi.mcpRemove(name));
    }}
    onDismiss={() => (confirmMcpRemove = null)}
  />
{/if}

{#if mcpSession}
  {const server = $derived(mcpSession)}
  <CompactDialog title={server.label} onDismiss={() => (mcpSession = null)}>
    {#snippet buttons()}
      <Button onclick={() => (mcpSession = null)} variant="outlined">{t("CANCEL")}</Button>
    {/snippet}
    <div class="flex flex-col gap-1.5">
      <ActionButton
        text={t("ACCOUNT_RELOGIN")}
        onclick={() => {
          void beginMcpLogin(server);
          mcpSession = null;
        }}
        class="w-full"
      />
      <ActionButton
        text={t("SIGN_OUT")}
        danger
        onclick={() => {
          mcpSignOut = server;
          mcpSession = null;
        }}
        class="w-full"
      />
    </div>
  </CompactDialog>
{/if}

{#if mcpSignOut}
  {const server = $derived(mcpSignOut)}
  <ConfirmDialog
    title={server.label}
    text={t("SIGN_OUT_CONFIRM", server.label)}
    confirmLabel={t("SIGN_OUT")}
    danger
    onConfirm={() => {
      void signOutMcp(server);
      mcpSignOut = null;
    }}
    onDismiss={() => (mcpSignOut = null)}
  />
{/if}

{#if mcpLogin}
  {const current = $derived(mcpLogin)}
  <SignInDialog
    title={current.server.label}
    confirmLabel={t("ACCOUNT_LOGIN")}
    hint={t("MCP_LOGIN_HINT")}
    url={current.url}
    field={t("URL")}
    busy={mcpSubmitting}
    error={mcpLoginError}
    onSubmit={(address) => void submitMcpLogin(address)}
    onDismiss={cancelMcpLogin}
  />
{/if}

{#if addingMcp}
  <CompactDialog title={t("MCP_SERVERS")} onDismiss={() => (addingMcp = false)}>
    {#snippet buttons()}
      <Button onclick={() => (addingMcp = false)} variant="outlined">{t("CANCEL")}</Button>
      <Button
        onclick={() => {
          addingMcp = false;
          const name = mcpName.trim();
          const target = mcpTarget.trim();
          if (connectorShown) {
            void runAction(async () => {
              const handoff = await claudeApi.mcpAddConnector(name, target);
              if (handoff.ok) connectorHandoff = handoff;
              return handoff;
            });
          } else {
            void runAction(() => claudeApi.mcpAdd(name, target, mcpTransport, mcpAuth, mcpEnv.split("\n")));
          }
        }}
        enabled={!!mcpName.trim() && !!mcpTarget.trim()}
      >
        {t("ADD")}
      </Button>
    {/snippet}
    <div class="flex flex-col gap-2.5">
      <InputField value={mcpName} oninput={(value) => (mcpName = value)} label={t("NAME")} singleLine />
      <SelectField
        label={t("TRANSPORT")}
        selected={mcpTransport}
        options={TRANSPORTS.map((value) => ({ value, label: value }))}
        onSelect={(value) => (mcpTransport = value)}
      />
      <InputField value={mcpTarget} oninput={(value) => (mcpTarget = value)} label={t("COMMAND_OR_URL")} singleLine />
      {#if mcpTransport === "stdio"}
        <InputField
          value={mcpEnv}
          oninput={(value) => (mcpEnv = value)}
          label={t("MCP_ENV")}
          placeholder={t("MCP_ENV_PLACEHOLDER")}
          minLines={2}
        />
      {:else}
        <SwitchRow
          title={t("MCP_CLAUDEAI_CONNECTOR")}
          summary={t("MCP_CLAUDEAI_CONNECTOR_SUMMARY")}
          checked={mcpConnector}
          onChange={(checked) => (mcpConnector = checked)}
        />
        {#if !mcpConnector}
          <AuthFields value={mcpAuth} kinds={AUTH_KINDS} onChange={(next) => (mcpAuth = next)} />
        {/if}
      {/if}
    </div>
  </CompactDialog>
{/if}

{#if reloadHeld}
  <PluginReloadDialog api={claudeApi} onDismiss={() => (reloadHeld = false)} />
{/if}

{#if actionError}
  {const message = $derived(actionError)}
  <CompactDialog title={t("ACTION_FAILED")} onDismiss={() => (actionError = null)}>
    {#snippet buttons()}
      <Button onclick={() => (actionError = null)}>{t("ACCEPT")}</Button>
    {/snippet}
    <p class="text-body-sm whitespace-pre-line text-on-surface-variant">{message}</p>
  </CompactDialog>
{/if}

{#if connectorHandoff}
  {const handoff = $derived(connectorHandoff)}
  <CompactDialog title={t("MCP_CLAUDEAI_CONNECTOR")} onDismiss={() => (connectorHandoff = null)}>
    {#snippet buttons()}
      <Button onclick={() => (connectorHandoff = null)} variant="outlined">{t("CANCEL")}</Button>
      {#if handoff.link}
        {const link = $derived(handoff.link)}
        <Button
          onclick={() => {
            connectorHandoff = null;
            openExternal(link);
          }}
        >
          {t("MCP_CLAUDEAI_CONNECTOR_OPEN")}
        </Button>
      {/if}
    {/snippet}
    <div class="flex flex-col gap-3.5">
      <p class="text-body-sm text-on-surface-variant">{t("MCP_CLAUDEAI_CONNECTOR_NEXT")}</p>
      {#if handoff.message}
        <CodeBlock code={handoff.message} capped />
      {/if}
    </div>
  </CompactDialog>
{/if}

{#if installOutput}
  {const output = $derived(installOutput)}
  <CompactDialog title={t("PLUGIN_INSTALL_OUTPUT")} onDismiss={() => (installOutput = null)}>
    {#snippet buttons()}
      <Button onclick={() => (installOutput = null)}>{t("ACCEPT")}</Button>
    {/snippet}
    <div class="flex flex-col gap-3.5">
      {#each output.notes as note (note)}
        <p class="text-body-sm text-on-surface-variant">{note}</p>
      {/each}
      {#if output.printed}
        <CodeBlock code={output.printed} capped />
      {/if}
    </div>
  </CompactDialog>
{/if}
