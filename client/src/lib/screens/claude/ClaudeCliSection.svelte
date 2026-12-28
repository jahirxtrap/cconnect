<script lang="ts">
  import FilePen from "@lucide/svelte/icons/file-pen";
  import FileText from "@lucide/svelte/icons/file-text";
  import FolderPen from "@lucide/svelte/icons/folder-pen";
  import FolderGit from "@lucide/svelte/icons/folder-git";
  import Package from "@lucide/svelte/icons/package";
  import RefreshCw from "@lucide/svelte/icons/refresh-cw";
  import { t } from "$lib/i18n/index.svelte";
  import { tabs } from "$lib/screens/chat/tabs.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { chatListFor } from "$lib/data/chatList.svelte";
  import { claudeStatus } from "$lib/data/claudeStatus.svelte";
  import { serverSettings } from "$lib/data/serverSettings.svelte";
  import { claudeApi } from "$lib/services/claudeApi";
  import { cliApi } from "$lib/services/cliApi";
  import { systemApi } from "$lib/services/systemApi";
  import RestartServerDialog from "$lib/screens/settings/RestartServerDialog.svelte";
  import { entryFor, entryText } from "$lib/screens/settings/settingsIndex";
  import { useSettingsDialog } from "$lib/screens/settings/useSettingsDialog.svelte";
  import { claudeChangelog, sdkChangelog } from "$lib/services/githubApi";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import ChangelogDialog from "$lib/ui/ChangelogDialog.svelte";
  import ClaudeIcon from "$lib/ui/ClaudeIcon.svelte";
  import CompactSwitch from "$lib/ui/CompactSwitch.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import PreferenceRow from "$lib/ui/PreferenceRow.svelte";
  import SettingsGroup from "$lib/ui/SettingsGroup.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import CliControls from "./CliControls.svelte";
  import ProjectPromptDialog from "./ProjectPromptDialog.svelte";
  import PromptDialog from "./PromptDialog.svelte";

  interface Props {
    enabled: boolean;
    tick?: number;
    pending: string;
    flash?: boolean;
  }

  const { enabled, tick = 0, pending, flash = false }: Props = $props();

  let sdkUpdating = $state(false);
  let sdkFailure = $state<string | null>(null);
  let sdkInstalled = $state<string | null>(null);
  let promptOpen = $state(false);
  let projectPromptFor = $state<string | null>(null);
  let commitPromptOpen = $state(false);

  const chat = $derived(tabs.state);
  const projects = $derived(chatListFor(backend.active)?.projects ?? []);
  const prompts = $derived(claudeStatus.prompts);

  const openProjectPrompt = () => {
    if (!projects.length) return;
    projectPromptFor = chat.contextProject ?? chat.withDefaultProject(projects)[0].projectKey;
  };

  useSettingsDialog("claude", (target) => {
    if (target === "user_prompt") promptOpen = true;
    if (target === "project_prompt") openProjectPrompt();
    if (target === "commit_prompt") commitPromptOpen = true;
  });

  let changelog = $state<{ sdk: boolean; version: string | null } | null>(null);

  const cli = $derived(claudeStatus.cli);
  const sdkAutoUpdate = $derived(serverSettings.snapshot?.sdkAutoUpdate ?? true);

  const updateSdk = async () => {
    const environment = backend.activeId;
    sdkUpdating = true;
    sdkFailure = null;
    const result = await cliApi.updateSdk();
    sdkUpdating = false;
    if (!result || environment !== backend.activeId) return;
    claudeStatus.sdk = { package: result.package, version: result.version };
    if (!result.ok) sdkFailure = result.message;
    else if (result.changed) sdkInstalled = result.version;
  };

  const setSdkAutoUpdate = (value: boolean) => {
    void serverSettings.update({ sdk_auto_update: value });
  };

  const rowSummary = (id: string) => {
    const entry = entryFor(id);
    return (entry ? entryText(entry) : "") || pending;
  };

  $effect(() => {
    void tick;
    void backend.activeId;
    void claudeStatus.loadCli();
    void serverSettings.load();
  });
</script>

<SettingsGroup label={t("CLI")}>
  <PreferenceRow icon={ClaudeIcon} title={t("CLI")} summary={rowSummary("cli")} {enabled} {flash}>
    {#snippet trailing()}
      <TooltipIconButton
        label={t("CHANGELOG")}
        {enabled}
        onclick={() => (changelog = { sdk: false, version: cli?.activeVersion ?? null })}
      >
        <FileText size={18} />
      </TooltipIconButton>
    {/snippet}
  </PreferenceRow>
  <CliControls info={cli} {enabled} onChanged={(value) => (claudeStatus.cli = value)} />
  <PreferenceRow icon={Package} title={t("SDK")} summary={rowSummary("sdk")} {enabled}>
    {#snippet trailing()}
      <TooltipIconButton
        label={t("CHANGELOG")}
        {enabled}
        onclick={() => (changelog = { sdk: true, version: claudeStatus.sdk?.version ?? null })}
      >
        <FileText size={18} />
      </TooltipIconButton>
    {/snippet}
  </PreferenceRow>
  <PreferenceRow
    icon={RefreshCw}
    title={t("SDK_AUTO_UPDATE")}
    summary={t("SDK_AUTO_UPDATE_SUMMARY")}
    {enabled}
    onclick={() => setSdkAutoUpdate(!sdkAutoUpdate)}
  >
    {#snippet trailing()}
      <CompactSwitch checked={sdkAutoUpdate} onCheckedChange={setSdkAutoUpdate} {enabled} />
    {/snippet}
  </PreferenceRow>
  <div class="px-4 py-3">
    <ActionButton
      text={sdkUpdating ? t("SDK_UPDATING") : t("SDK_UPDATE")}
      enabled={enabled && !sdkUpdating && !!claudeStatus.sdk}
      onclick={() => void updateSdk()}
      class="w-full"
    />
    {#if sdkFailure}
      <ErrorText text={sdkFailure} class="mt-2.5" />
    {/if}
  </div>
  <PreferenceRow
    icon={FilePen}
    title={t("USER_PROMPT")}
    summary={rowSummary("user_prompt")}
    enabled={enabled && !!prompts}
    onclick={() => (promptOpen = true)}
  />
  <PreferenceRow
    icon={FolderGit}
    title={t("COMMIT_PROMPT")}
    summary={t("COMMIT_PROMPT_SUMMARY")}
    enabled={enabled && !!prompts}
    onclick={() => (commitPromptOpen = true)}
  />
  {#if projects.length}
    <PreferenceRow
      icon={FolderPen}
      title={t("PROJECT_PROMPT")}
      summary={rowSummary("project_prompt")}
      enabled={enabled && !!prompts}
      onclick={openProjectPrompt}
    />
  {/if}
</SettingsGroup>

{#if prompts && promptOpen}
  <PromptDialog
    initial={prompts.user}
    title={t("USER_PROMPT")}
    summary={t("USER_PROMPT_SUMMARY")}
    onConfirm={(text) => {
      promptOpen = false;
      void claudeApi.setUserPrompt(text).then((ok) => {
        if (ok) claudeStatus.keepPrompts({ user: text });
      });
    }}
    onDismiss={() => (promptOpen = false)}
  />
{/if}

{#if prompts && commitPromptOpen}
  <PromptDialog
    initial={prompts.commit}
    title={t("COMMIT_PROMPT")}
    summary={t("COMMIT_PROMPT_SUMMARY")}
    onConfirm={(text) => {
      commitPromptOpen = false;
      void claudeApi.setCommitPrompt(text).then((ok) => {
        if (ok) claudeStatus.keepPrompts({ commit: text });
      });
    }}
    onDismiss={() => (commitPromptOpen = false)}
  />
{/if}

{#if prompts && projectPromptFor}
  <ProjectPromptDialog
    projects={chat.withDefaultProject(projects)}
    prompts={prompts.projects}
    initialProject={projectPromptFor}
    locked={!!chat.lockedProject}
    onSave={(project, text) => {
      projectPromptFor = null;
      void claudeApi.setProjectPrompt(project, text).then((ok) => {
        if (ok) claudeStatus.keepPrompts({ projects: { ...prompts.projects, [project]: text } });
      });
    }}
    onDismiss={() => (projectPromptFor = null)}
  />
{/if}

{#if sdkInstalled}
  <RestartServerDialog
    text={t("RESTART_SERVER_SDK_CONFIRM", sdkInstalled)}
    onConfirm={() => {
      sdkInstalled = null;
      void systemApi.restart();
    }}
    onDismiss={() => (sdkInstalled = null)}
  />
{/if}

{#if changelog}
  {const notes = $derived(changelog)}
  <ChangelogDialog
    load={() => (notes.sdk ? sdkChangelog(notes.version) : claudeChangelog(notes.version))}
    limitHeight={false}
    onDismiss={() => (changelog = null)}
  />
{/if}
