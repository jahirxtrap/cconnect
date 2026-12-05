<script lang="ts">
  import BotMessageSquare from "@lucide/svelte/icons/bot-message-square";
  import CircleUser from "@lucide/svelte/icons/circle-user";
  import Eye from "@lucide/svelte/icons/eye";
  import Lock from "@lucide/svelte/icons/lock";
  import Shield from "@lucide/svelte/icons/shield";
  import Flame from "@lucide/svelte/icons/flame";
  import Sparkles from "@lucide/svelte/icons/sparkles";
  import Unplug from "@lucide/svelte/icons/unplug";
  import MessagesSquare from "@lucide/svelte/icons/messages-square";
  import Puzzle from "@lucide/svelte/icons/puzzle";
  import Server from "@lucide/svelte/icons/server";
  import ServerCog from "@lucide/svelte/icons/server-cog";
  import { joined } from "$lib/data/format";
  import { loads } from "$lib/data/inflight";
  import { screenFor } from "$lib/app/screens";
  import { KeyGate } from "$lib/data/keyGate.svelte";
  import { serverSettings } from "$lib/data/serverSettings.svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { useAgents } from "$lib/services/agents.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { optionLabel, servedModel } from "$lib/services/capabilitiesApi";
  import { databases } from "$lib/services/databases.svelte";
  import { isLocalProfile, localServer } from "$lib/services/localServer.svelte";
  import { type SettingsPatch } from "$lib/services/settingsApi";
  import { systemApi, type ServerUpdate } from "$lib/services/systemApi";
  import { permissionWarning } from "$lib/screens/chat/permissionStyle";
  import { tabs } from "$lib/screens/chat/tabs.svelte";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import CompactSwitch from "$lib/ui/CompactSwitch.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import PreferenceSelect from "$lib/ui/PreferenceSelect.svelte";
  import PreferenceRow from "$lib/ui/PreferenceRow.svelte";
  import { PREFERENCE_ICON_SIZE, PREFERENCE_ROW_CLASS } from "$lib/ui/preferenceRow";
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
  import { entryFor, entryHint, type SettingsDialog } from "./settingsIndex";
  import { useSettingsDialog } from "./useSettingsDialog.svelte";
  import ToolsDialog from "./ToolsDialog.svelte";
  import VisibilityDialog from "./VisibilityDialog.svelte";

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
  let repo = $state<ServerUpdate | null>(null);
  let checkingUpdate = $state(false);
  let updating = $state(false);
  let failure = $state<string | null>(null);
  let confirmingPermission = $state<{ mode: string; warning: string } | null>(null);

  const version = $derived(serverStatus.version?.serverVersion ?? null);

  const versionSummary = $derived(
    joined(version ? t("VERSION_LABEL", version) : null, repo?.revision),
  );

  const packaged = $derived(repo?.source === "package");
  const updateAvailable = $derived(packaged ? !!repo?.latest : (repo?.behind ?? 0) > 0);
  const serverModified = $derived((repo?.ahead ?? 0) > 0 || repo?.dirty === true);

  const localInfo = $derived(localServer.info);
  const managedHere = $derived(
    localServer.native && localInfo.managed && isLocalProfile(backend.active, localInfo.port),
  );

  const applyUpdate = async () => {
    if (!repo?.changed) return;
    if (packaged && managedHere) localServer.restart();
    else await systemApi.restart();
  };

  const updateLabel = $derived(
    updating
      ? t("SERVER_UPDATING")
      : updateAvailable
        ? t("UPDATE_ACTION")
        : checkingUpdate
          ? t("CHECKING_UPDATES")
          : t("CHECK_UPDATES"),
  );

  const checkUpdate = async () => {
    checkingUpdate = true;
    failure = null;
    repo = await systemApi.checkUpdate();
    checkingUpdate = false;
  };

  const runUpdate = async () => {
    updating = true;
    if (packaged && managedHere) {
      const output = await localServer.update();
      updating = false;
      repo = await systemApi.checkUpdate();
      failure = output === null ? t("SERVER_UPDATE_FAILED") : null;
      if (!failure) await applyUpdate();
      return;
    }
    const result = await systemApi.update();
    updating = false;
    if (result) repo = result;
    await applyUpdate();
  };

  const snapshot = $derived(serverSettings.snapshot);
  const capabilities = $derived(serverSettings.capabilities);
  const loading = $derived(serverSettings.loading);
  const ready = $derived(serverSettings.ready);

  const load = () =>
    loads.track(
      (async () => {
        await serverSettings.load();
        if (backend.configured) await checkUpdate();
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

  {#if snapshot && snapshot.modSurfaces !== null}
    {@const modsOn = snapshot.modSurfaces}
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

  <div class="{PREFERENCE_ROW_CLASS} {ready ? '' : 'opacity-40'} {flash ? 'flash-highlight' : ''}">
    <ServerCog size={PREFERENCE_ICON_SIZE} class="shrink-0 text-on-surface-variant" />
    <div class="min-w-0 flex-1">
      <p class="truncate text-item-title">{t("SERVER_VERSION")}</p>
      <p class="truncate text-body-sm text-on-surface-variant">
        {ready ? versionSummary : loading ? t("CONNECTING") : t("SERVER_UNAVAILABLE")}
      </p>
      {#if ready && serverStatus.serverOutdated}
        <ErrorText text={t("COMPAT_SERVER_OUTDATED")} />
      {/if}
      {#if updateAvailable}
        <p class="text-body-sm text-accent">
          {packaged ? t("UPDATE_AVAILABLE", repo?.latest ?? "") : plural("SERVER_BEHIND", repo?.behind ?? 0)}
        </p>
      {:else if repo && !repo.ok}
        <p class="text-body-sm text-on-surface-variant">{t("UPDATE_CHECK_FAILED")}</p>
      {:else if (repo?.tracked || packaged) && repo?.ok}
        <p class="text-body-sm text-on-surface-variant">
          {serverModified ? t("SERVER_MODIFIED") : t("UP_TO_DATE")}
        </p>
      {/if}
    </div>
  </div>

  {#if !repo || repo.tracked || packaged}
    <div class="px-4 py-3">
      <ActionButton
        class="w-full"
        text={updateLabel}
        enabled={ready && !checkingUpdate && !updating}
        onclick={() => void (updateAvailable ? runUpdate() : checkUpdate())}
      />
      {#if failure}
        <ErrorText text={failure} class="mt-2.5" />
      {:else if repo?.message && !repo.ok}
        <ErrorText text={repo.message} class="mt-2.5" />
      {/if}
    </div>
  {/if}
</SettingsGroup>

{#if dialog === "environments"}
  <EnvironmentsDialog onDismiss={() => (dialog = null)} />
{/if}

{#if dialog === "generation" && snapshot && capabilities}
  <GenerationDialog
    {capabilities}
    model={servedModel(capabilities, snapshot.model)}
    effort={snapshot.effort}
    ultracode={snapshot.ultracode}
    outputStyle={snapshot.outputStyle}
    streaming={snapshot.streaming}
    todoTools={snapshot.todoTools}
    codeMode={snapshot.codeMode}
    chatLanguage={snapshot.chatLanguage}
    alwaysThinking={snapshot.alwaysThinking}
    autoCompact={snapshot.autoCompact}
    autoCompactWindow={snapshot.autoCompactWindow}
    compactMin={snapshot.autoCompactWindowMin}
    compactMax={snapshot.autoCompactWindowMax}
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
        todo_tools: values.todoTools,
        code_mode: values.codeMode,
        chat_language: values.chatLanguage,
        always_thinking: values.alwaysThinking,
        auto_compact: values.autoCompact,
        ...(snapshot.autoCompactWindowMin !== null ? { auto_compact_window: values.autoCompactWindow } : {}),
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
    simple={snapshot.simpleMode ? "on" : "off"}
    thinking={snapshot.showThinking}
    toolUse={snapshot.showToolUse}
    fileChange={snapshot.showFileChange}
    hooks={snapshot.showHooks}
    compact={snapshot.showCompact}
    tokens={snapshot.showTokens ? "on" : "off"}
    timings={snapshot.showToolTime ? "on" : "off"}
    onConfirm={(values) =>
      void apply({
        simple_mode: values.simple === "on",
        show_thinking: values.thinking,
        show_tool_use: values.toolUse,
        show_file_change: values.fileChange,
        show_hooks: values.hooks,
        show_compact: values.compact,
        show_tokens: values.tokens === "on",
        show_tool_time: values.timings === "on",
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
  {@const { mode, warning } = confirmingPermission}
  <ConfirmDialog
    title={optionLabel(capabilities?.permissionModes, mode)}
    text={t(warning)}
    confirmLabel={t("CONFIRM")}
    danger
    onConfirm={() => {
      void apply({ permission_mode: mode });
      confirmingPermission = null;
    }}
    onDismiss={() => (confirmingPermission = null)}
  />
{/if}

{#if driversGate.asking}
  <SecurityKeyDialog
    rejected={driversGate.rejected}
    onConfirm={(key) => driversGate.confirm(key)}
    onDismiss={() => driversGate.dismiss()}
  />
{/if}
