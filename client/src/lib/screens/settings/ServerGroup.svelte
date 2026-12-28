<script lang="ts">
  import BotMessageSquare from "@lucide/svelte/icons/bot-message-square";
  import CircleUser from "@lucide/svelte/icons/circle-user";
  import Eye from "@lucide/svelte/icons/eye";
  import Lock from "@lucide/svelte/icons/lock";
  import Shield from "@lucide/svelte/icons/shield";
  import Flame from "@lucide/svelte/icons/flame";
  import FolderClock from "@lucide/svelte/icons/folder-clock";
  import KeyRound from "@lucide/svelte/icons/key-round";
  import Sparkles from "@lucide/svelte/icons/sparkles";
  import Unplug from "@lucide/svelte/icons/unplug";
  import MessagesSquare from "@lucide/svelte/icons/messages-square";
  import Puzzle from "@lucide/svelte/icons/puzzle";
  import Server from "@lucide/svelte/icons/server";
  import { loads } from "$lib/data/inflight";
  import { screenFor } from "$lib/app/screens";
  import { judgeKey, KeyGate } from "$lib/data/keyGate.svelte";
  import { securityKeys } from "$lib/data/securityKeys.svelte";
  import { serverSettings } from "$lib/data/serverSettings.svelte";
  import { serverUpdates } from "$lib/data/serverUpdate.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { useAgents } from "$lib/services/agents.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { optionLabel, servedModel } from "$lib/services/capabilitiesApi";
  import { databases } from "$lib/services/databases.svelte";
  import { systemApi } from "$lib/services/systemApi";
  import { type SettingsPatch } from "$lib/services/settingsApi";
  import { permissionWarning } from "$lib/screens/chat/permissionStyle";
  import { tabs } from "$lib/screens/chat/tabs.svelte";
  import CompactSwitch from "$lib/ui/CompactSwitch.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import PreferenceSelect from "$lib/ui/PreferenceSelect.svelte";
  import PreferenceRow from "$lib/ui/PreferenceRow.svelte";
  import SecurityKeyDialog from "$lib/ui/SecurityKeyDialog.svelte";
  import SelectDialog from "$lib/ui/SelectDialog.svelte";
  import SettingsGroup from "$lib/ui/SettingsGroup.svelte";
  import StatusDot from "$lib/ui/StatusDot.svelte";
  import AgentsDialog from "$lib/screens/agents/AgentsDialog.svelte";
  import DriversDialog from "$lib/screens/databases/DriversDialog.svelte";
  import ChatsDialog from "./ChatsDialog.svelte";
  import EnvironmentsDialog from "./EnvironmentsDialog.svelte";
  import GenerationDialog from "./GenerationDialog.svelte";
  import PrivacyDialog from "./PrivacyDialog.svelte";
  import SessionsDialog from "./SessionsDialog.svelte";
  import SharedDialog from "./SharedDialog.svelte";
  import ServerVersion from "./ServerVersion.svelte";
  import { entryFor, entryHint, type SettingsDialog } from "./settingsIndex";
  import { keyGated } from "./settingsValues";
  import { useSettingsDialog } from "./useSettingsDialog.svelte";
  import ToolsDialog from "./ToolsDialog.svelte";
  import VisibilityDialog, { flagText } from "./VisibilityDialog.svelte";

  interface Props {
    tick?: number;
    flash?: boolean;
  }

  const { tick = 0, flash = false }: Props = $props();

  useAgents();

  let dialog = $state<SettingsDialog | null>(null);

  const driversGate = new KeyGate();

  $effect(() => {
    if (dialog === "drivers") void databases.refresh(backend.active);
  });
  let confirmingPermission = $state<{ mode: string; warning: string } | null>(null);
  const permissionGate = new KeyGate();

  const snapshot = $derived(serverSettings.snapshot);
  const capabilities = $derived(serverSettings.capabilities);
  const loading = $derived(serverSettings.loading);
  const ready = $derived(serverSettings.ready);

  const load = () =>
    loads.track(
      (async () => {
        await serverSettings.load();
        if (backend.configured) await serverUpdates.check();
      })(),
    );

  const hintOf = (id: string) => {
    const entry = entryFor(id);
    return entry ? entryHint(entry) : "";
  };

  const rowSummary = (id: string) => (ready ? hintOf(id) : loading ? t("CONNECTING") : t("SERVER_UNAVAILABLE"));

  const apply = async (patch: SettingsPatch) => {
    dialog = null;
    await serverSettings.update(patch);
  };

  const pickPermission = (mode: string) => {
    const warning = permissionWarning(mode, snapshot?.permissionMode ?? "");
    if (warning) {
      dialog = null;
      confirmingPermission = { mode, warning };
    } else void apply({ permission_mode: mode });
  };

  const confirmPermission = async (mode: string) => {
    confirmingPermission = null;
    if ((await permissionGate.run((key) => systemApi.checkKey(key))).ok) await apply({ permission_mode: mode });
  };

  const permissionOptions = $derived(
    (capabilities?.permissionModes ?? []).map((item) => ({ value: item.id, label: item.label })),
  );
  const accountOptions = $derived((capabilities?.accounts ?? []).map((item) => ({ value: item.id, label: item.label })));

  $effect(() => {
    void backend.activeId;
    void tabs.state.connected;
    void tick;
    void load();
  });

  const highlight = useSettingsDialog("server", (target) => (dialog = target));

  const gated = $derived(keyGated());
  const storedKey = $derived(securityKeys.keyFor(backend.active));
  let keyRejected = $state(false);

  const checkKey = async (key: string) => {
    const profile = backend.active;
    const result = await systemApi.checkKey(key);
    judgeKey(profile, key, result);
    return result.ok;
  };

  $effect(() => {
    if (gated && ready && storedKey && securityKeys.unlocked(backend.active) === null) void checkKey(storedKey);
  });

  const saveKey = async (key: string) => {
    if (!(await checkKey(key))) {
      keyRejected = true;
      return;
    }
    securityKeys.setFor(backend.active, key);
    keyRejected = false;
    dialog = null;
  };

  const forgetKey = () => {
    securityKeys.forget();
    keyRejected = false;
    dialog = null;
  };
</script>

<SettingsGroup label={t("SETTINGS_CONNECTIVITY")}>
  <PreferenceRow
    icon={Server}
    title={t("ENVIRONMENTS")}
    summary={hintOf("environments")}
    onclick={() => (dialog = "environments")}
  />
</SettingsGroup>

<SettingsGroup label={t("SETTINGS_SERVER")}>
  {#snippet labelTrailing()}
    <StatusDot class={ready ? "bg-green" : "bg-red"} {loading} />
  {/snippet}

  {#if gated}
    <PreferenceRow
      icon={KeyRound}
      title={t("SECURITY_KEY")}
      summary={rowSummary("security_key")}
      enabled={ready}
      onclick={() => (dialog = "security_key")}
    />
  {/if}

  <PreferenceRow
    icon={Sparkles}
    title={t("GENERATION")}
    summary={rowSummary("generation")}
    enabled={ready}
    onclick={() => (dialog = "generation")}
  />

  <PreferenceRow
    icon={Unplug}
    title={t("TOOLS")}
    summary={rowSummary("tools")}
    enabled={ready}
    onclick={() => (dialog = "tools")}
  />

  <PreferenceRow
    icon={BotMessageSquare}
    title={t("AGENTS")}
    summary={rowSummary("agents")}
    enabled={ready}
    onclick={() => (dialog = "agents")}
  />

  <PreferenceRow
    icon={screenFor("databases").icon}
    title={t("DATABASES")}
    summary={rowSummary("databases")}
    enabled={ready}
    onclick={() => (dialog = "drivers")}
  />

  {#if layout.mobile}
    <PreferenceRow
      icon={Shield}
      title={t("PERMISSIONS")}
      summary={rowSummary("permissions")}
      enabled={ready}
      onclick={() => (dialog = "permissions")}
    />
  {:else}
    <PreferenceSelect
      icon={Shield}
      title={t("PERMISSIONS")}
      options={permissionOptions}
      selected={snapshot?.permissionMode ?? ""}
      onSelect={pickPermission}
      enabled={ready && !!snapshot}
      flash={highlight.is("permissions")}
    />
  {/if}

  <PreferenceRow
    icon={Lock}
    title={t("PRIVACY")}
    summary={rowSummary("privacy")}
    enabled={ready}
    onclick={() => (dialog = "privacy")}
  />

  <PreferenceRow
    icon={Eye}
    title={t("VISIBILITY")}
    summary={rowSummary("visibility")}
    enabled={ready}
    onclick={() => (dialog = "visibility")}
  />

  <PreferenceRow
    icon={MessagesSquare}
    title={t("CHATS")}
    summary={rowSummary("chats")}
    enabled={ready}
    onclick={() => (dialog = "chats")}
  />

  <PreferenceRow
    icon={Flame}
    title={t("SESSIONS")}
    summary={rowSummary("sessions")}
    enabled={ready}
    onclick={() => (dialog = "sessions")}
  />

  <PreferenceRow
    icon={FolderClock}
    title={t("SHARED")}
    summary={rowSummary("shared")}
    enabled={ready}
    onclick={() => (dialog = "shared")}
  />

  {#if snapshot && snapshot.modSurfaces !== null}
    {const modsOn = $derived(snapshot.modSurfaces)}
    <PreferenceRow
      icon={Puzzle}
      title={t("MODS")}
      summary={rowSummary("mod_surfaces")}
      enabled={ready}
      flash={highlight.is("mod_surfaces")}
      onclick={() => void apply({ mod_surfaces: !modsOn })}
    >
      {#snippet trailing()}
        <CompactSwitch checked={modsOn} onCheckedChange={(value) => void apply({ mod_surfaces: value })} />
      {/snippet}
    </PreferenceRow>
  {/if}

  {#if (capabilities?.accounts.length ?? 0) > 1}
    {#if layout.mobile}
      <PreferenceRow
        icon={CircleUser}
        title={t("ACCOUNT")}
        summary={rowSummary("account")}
        enabled={ready}
        onclick={() => (dialog = "account")}
      />
    {:else}
      <PreferenceSelect
        icon={CircleUser}
        title={t("ACCOUNT")}
        options={accountOptions}
        selected={snapshot?.account ?? ""}
        onSelect={(value) => void apply({ account: value })}
        enabled={ready && !!snapshot}
        flash={highlight.is("account")}
      />
    {/if}
  {/if}

  <ServerVersion {ready} {loading} {flash} />
</SettingsGroup>

{#if dialog === "environments"}
  <EnvironmentsDialog onDismiss={() => (dialog = null)} />
{/if}

{#if dialog === "security_key"}
  <SecurityKeyDialog
    rejected={keyRejected}
    confirmText={t("SAVE")}
    onConfirm={(key) => void saveKey(key)}
    onForget={storedKey ? forgetKey : null}
    onDismiss={() => {
      keyRejected = false;
      dialog = null;
    }}
  />
{/if}

{#if dialog === "generation" && snapshot && capabilities}
  <GenerationDialog
    {capabilities}
    model={servedModel(capabilities, snapshot.model)}
    effort={snapshot.effort}
    ultracode={snapshot.ultracode}
    outputStyle={snapshot.outputStyle}
    streaming={snapshot.streaming}
    quickReply={snapshot.quickReply}
    todoTools={snapshot.todoTools}
    codeMode={snapshot.codeMode}
    chatLanguage={snapshot.chatLanguage}
    alwaysThinking={snapshot.alwaysThinking}
    autoCompact={snapshot.autoCompact}
    autoCompactWindow={snapshot.autoCompactWindow}
    compactMin={snapshot.autoCompactWindowMin}
    compactMax={snapshot.autoCompactWindowMax}
    precomputeCompact={snapshot.precomputeCompact}
    instructionFiles={snapshot.instructionFiles}
    subagentEffort={snapshot.subagentEffort}
    blockOutsideWrites={snapshot.blockOutsideWrites}
    onConfirm={(values) =>
      void apply({
        model: values.model,
        effort: values.effort,
        ultracode: values.ultracode,
        output_style: values.outputStyle,
        streaming: values.streaming,
        quick_reply: values.quickReply,
        todo_tools: values.todoTools,
        code_mode: values.codeMode,
        chat_language: values.chatLanguage,
        always_thinking: values.alwaysThinking,
        auto_compact: values.autoCompact,
        ...(snapshot.autoCompactWindowMin !== null ? { auto_compact_window: values.autoCompactWindow } : {}),
        precompute_compact: values.precomputeCompact,
        ...(snapshot.instructionFiles !== null ? { instruction_files: values.instructionFiles } : {}),
        subagent_effort: values.subagentEffort,
        block_outside_writes: values.blockOutsideWrites,
      })}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "tools" && snapshot && capabilities}
  <ToolsDialog
    tools={capabilities.mcpTools}
    disabled={snapshot.mcpDisabled}
    browserView={snapshot.browserView}
    suggestions={snapshot.suggestions}
    drawings={snapshot.drawings}
    onConfirm={(mcp_disabled, browser_view, suggestions, drawings) =>
      void apply({ mcp_disabled, browser_view, suggestions, drawings })}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "agents"}
  <AgentsDialog onDismiss={() => (dialog = null)} />
{:else if dialog === "drivers"}
  <DriversDialog gate={driversGate} onDismiss={() => (dialog = null)} />
{:else if dialog === "permissions" && snapshot}
  <SelectDialog
    title={t("PERMISSION_MODE")}
    options={permissionOptions}
    selected={snapshot.permissionMode}
    onSelect={pickPermission}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "visibility" && snapshot}
  <VisibilityDialog
    simple={flagText(snapshot.simpleMode)}
    steps={flagText(snapshot.groupSteps)}
    thinking={snapshot.showThinking}
    toolUse={snapshot.showToolUse}
    fileChange={snapshot.showFileChange}
    hooks={snapshot.showHooks}
    notices={snapshot.showNotices}
    compact={snapshot.showCompact}
    tokens={flagText(snapshot.showTokens)}
    timings={flagText(snapshot.showTimings)}
    onConfirm={(values) =>
      void apply({
        simple_mode: values.simple === "on",
        group_steps: values.steps === "on",
        show_thinking: values.thinking,
        show_tool_use: values.toolUse,
        show_file_change: values.fileChange,
        show_hooks: values.hooks,
        show_notices: values.notices,
        show_compact: values.compact,
        show_tokens: values.tokens === "on",
        show_timings: values.timings === "on",
      })}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "chats" && snapshot}
  <ChatsDialog
    trashEnabled={snapshot.trashEnabled}
    retentionDays={snapshot.retentionDays}
    retentionMin={snapshot.retentionMin}
    retentionMax={snapshot.retentionMax}
    onConfirm={(trash_enabled, retention_days) => void apply({ trash_enabled, retention_days })}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "sessions" && snapshot}
  <SessionsDialog
    persistent={snapshot.persistentSessions}
    grace={snapshot.sessionGrace}
    limit={snapshot.sessionLimit}
    reserve={snapshot.memoryReserve}
    onConfirm={(persistent_sessions, session_grace, session_limit, memory_reserve) =>
      void apply({ persistent_sessions, session_grace, session_limit, memory_reserve })}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "shared" && snapshot}
  <SharedDialog
    days={snapshot.tempDays}
    choices={snapshot.tempDayChoices}
    onConfirm={(temp_days) => void apply({ temp_days })}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "privacy" && snapshot}
  <PrivacyDialog
    remoteControl={snapshot.remoteControl}
    coAuthored={snapshot.coAuthored}
    sessionUpload={snapshot.sessionUpload}
    dataSharing={snapshot.dataSharing}
    dataSharingLevels={snapshot.dataSharingLevels}
    dataSharingInherited={snapshot.dataSharingInherited}
    errorReports={snapshot.errorReports}
    errorReportsInherited={snapshot.errorReportsInherited}
    onConfirm={(values) =>
      void apply({
        remote_control: values.remoteControl,
        co_authored: values.coAuthored,
        session_upload: values.sessionUpload,
        data_sharing: values.dataSharing,
        error_reports: values.errorReports,
      })}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "account" && snapshot}
  <SelectDialog
    title={t("ACCOUNT")}
    options={accountOptions}
    selected={snapshot.account}
    onSelect={(value) => void apply({ account: value })}
    onDismiss={() => (dialog = null)}
  />
{/if}

{#if confirmingPermission}
  {const { mode, warning } = $derived(confirmingPermission)}
  <ConfirmDialog
    title={optionLabel(capabilities?.permissionModes, mode)}
    text={t(warning)}
    confirmLabel={t("CONFIRM")}
    danger
    gate={permissionGate}
    onConfirm={() => void confirmPermission(mode)}
    onDismiss={() => (confirmingPermission = null)}
  />
{/if}

{#if permissionGate.asking}
  <SecurityKeyDialog
    rejected={permissionGate.rejected}
    onConfirm={(key) => permissionGate.confirm(key)}
    onDismiss={() => permissionGate.dismiss()}
  />
{/if}

{#if driversGate.asking}
  <SecurityKeyDialog
    rejected={driversGate.rejected}
    onConfirm={(key) => driversGate.confirm(key)}
    onDismiss={() => driversGate.dismiss()}
  />
{/if}
