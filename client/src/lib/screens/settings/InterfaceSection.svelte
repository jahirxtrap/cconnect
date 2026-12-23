<script lang="ts">
  import Clock from "@lucide/svelte/icons/clock";
  import Expand from "@lucide/svelte/icons/expand";
  import ExternalLink from "@lucide/svelte/icons/external-link";
  import Fullscreen from "@lucide/svelte/icons/fullscreen";
  import History from "@lucide/svelte/icons/history";
  import ListOrdered from "@lucide/svelte/icons/list-ordered";
  import Puzzle from "@lucide/svelte/icons/puzzle";
  import Timer from "@lucide/svelte/icons/timer";
  import UnfoldHorizontal from "@lucide/svelte/icons/unfold-horizontal";
  import { CHAT_VIEW } from "$lib/app/screens";
  import { chatTerminals } from "$lib/data/chatTerminals.svelte";
  import { settings, type ChatOpenMode, type ChatTerminalScreen } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { agentTabs } from "$lib/screens/agents/agentTabs.svelte";
  import { tabs } from "$lib/screens/chat/tabs.svelte";
  import CompactSwitch from "$lib/ui/CompactSwitch.svelte";
  import PreferenceRow from "$lib/ui/PreferenceRow.svelte";
  import SegmentedButtons from "$lib/ui/SegmentedButtons.svelte";
  import SelectDialog from "$lib/ui/SelectDialog.svelte";
  import SettingsGroup from "$lib/ui/SettingsGroup.svelte";
  import { rowHint, type SettingsDialog } from "./settingsIndex";
  import { chatOpenModeOptions, chatTerminalScreenOptions } from "./settingsValues";
  import { useSettingsDialog } from "./useSettingsDialog.svelte";

  const MOBILE_ROWS: readonly SettingsDialog[] = ["chat_open_mode", "chat_terminal_screen"];

  let dialog = $state<SettingsDialog | null>(null);

  const openModes = $derived(chatOpenModeOptions());
  const screens = $derived(chatTerminalScreenOptions());

  const chooseOpenMode = (mode: ChatOpenMode) => {
    if (mode === settings.chatOpenMode) return;
    if (mode === "terminal") chatTerminals.waitFor([...tabs.list, ...agentTabs.list]);
    settings.chatOpenMode = mode;
  };

  const highlight = useSettingsDialog("interface", (opened) => (dialog = opened), MOBILE_ROWS);
</script>

<SettingsGroup label={t("SETTINGS_INTERFACE")}>
  {#if layout.mobile}
    <PreferenceRow
      icon={CHAT_VIEW.icon}
      title={t("CHAT_OPEN_MODE")}
      summary={rowHint("chat_open_mode")}
      onclick={() => (dialog = "chat_open_mode")}
    />
    {#if settings.chatOpenMode === "terminal"}
      <PreferenceRow
        icon={Fullscreen}
        title={t("CHAT_TERMINAL_SCREEN")}
        summary={rowHint("chat_terminal_screen")}
        onclick={() => (dialog = "chat_terminal_screen")}
      />
    {/if}
  {:else}
    <PreferenceRow
      icon={CHAT_VIEW.icon}
      title={t("CHAT_OPEN_MODE")}
      summary={t("CHAT_OPEN_MODE_SUMMARY")}
      flash={highlight.is("chat_open_mode")}
    >
      {#snippet trailing()}
        <SegmentedButtons
          options={openModes.map((option) => option.label)}
          selected={openModes.findIndex((option) => option.value === settings.chatOpenMode)}
          onSelect={(index) => chooseOpenMode(openModes[index].value as ChatOpenMode)}
          shortcuts={false}
        />
      {/snippet}
    </PreferenceRow>
    {#if settings.chatOpenMode === "terminal"}
      <PreferenceRow
        icon={Fullscreen}
        title={t("CHAT_TERMINAL_SCREEN")}
        summary={t("CHAT_TERMINAL_SCREEN_SUMMARY")}
        flash={highlight.is("chat_terminal_screen")}
      >
        {#snippet trailing()}
          <SegmentedButtons
            options={screens.map((option) => option.label)}
            selected={screens.findIndex((option) => option.value === settings.chatTerminalScreen)}
            onSelect={(index) => (settings.chatTerminalScreen = screens[index].value as ChatTerminalScreen)}
            shortcuts={false}
          />
        {/snippet}
      </PreferenceRow>
    {/if}
  {/if}
  <PreferenceRow
    icon={Clock}
    title={t("SHOW_TIMESTAMPS")}
    summary={rowHint("timestamps")}
    onclick={() => (settings.showTimestamps = !settings.showTimestamps)}
  >
    {#snippet trailing()}
      <CompactSwitch checked={settings.showTimestamps} onCheckedChange={(value) => (settings.showTimestamps = value)} />
    {/snippet}
  </PreferenceRow>
  <PreferenceRow
    icon={Timer}
    title={t("SHOW_ELAPSED_TIME")}
    summary={rowHint("elapsed_time")}
    onclick={() => (settings.showElapsedTime = !settings.showElapsedTime)}
  >
    {#snippet trailing()}
      <CompactSwitch checked={settings.showElapsedTime} onCheckedChange={(value) => (settings.showElapsedTime = value)} />
    {/snippet}
  </PreferenceRow>
  <PreferenceRow
    icon={History}
    title={t("SHOW_LAST_USED")}
    summary={rowHint("last_used")}
    onclick={() => (settings.showLastUsed = !settings.showLastUsed)}
  >
    {#snippet trailing()}
      <CompactSwitch checked={settings.showLastUsed} onCheckedChange={(value) => (settings.showLastUsed = value)} />
    {/snippet}
  </PreferenceRow>
  {#if !layout.mobile}
    <PreferenceRow
      icon={UnfoldHorizontal}
      title={t("CHAT_FULL_WIDTH")}
      summary={rowHint("chat_width")}
      flash={highlight.is("chat_width")}
      onclick={() => (settings.chatFullWidth = !settings.chatFullWidth)}
    >
      {#snippet trailing()}
        <CompactSwitch checked={settings.chatFullWidth} onCheckedChange={(value) => (settings.chatFullWidth = value)} />
      {/snippet}
    </PreferenceRow>
  {/if}
  <PreferenceRow
    icon={ExternalLink}
    title={t("CONFIRM_EXTERNAL_LINKS")}
    summary={rowHint("external_links")}
    onclick={() => (settings.confirmExternalLinks = !settings.confirmExternalLinks)}
  >
    {#snippet trailing()}
      <CompactSwitch
        checked={settings.confirmExternalLinks}
        onCheckedChange={(value) => (settings.confirmExternalLinks = value)}
      />
    {/snippet}
  </PreferenceRow>
  <PreferenceRow
    icon={Puzzle}
    title={t("MOD_BAND_HANDLE")}
    summary={rowHint("mod_band_handle")}
    onclick={() => (settings.modBandHandle = !settings.modBandHandle)}
  >
    {#snippet trailing()}
      <CompactSwitch checked={settings.modBandHandle} onCheckedChange={(value) => (settings.modBandHandle = value)} />
    {/snippet}
  </PreferenceRow>
</SettingsGroup>

<SettingsGroup label={t("FILES")}>
  {#if !layout.mobile}
    <PreferenceRow
      icon={Expand}
      title={t("CHAT_FILES")}
      summary={rowHint("chat_files")}
      onclick={() => (settings.chatViewFull = !settings.chatViewFull)}
    >
      {#snippet trailing()}
        <CompactSwitch checked={settings.chatViewFull} onCheckedChange={(value) => (settings.chatViewFull = value)} />
      {/snippet}
    </PreferenceRow>
  {/if}
  <PreferenceRow
    icon={ListOrdered}
    title={t("LINE_NUMBERS")}
    summary={rowHint("line_numbers")}
    onclick={() => (settings.codeLineNumbers = !settings.codeLineNumbers)}
  >
    {#snippet trailing()}
      <CompactSwitch checked={settings.codeLineNumbers} onCheckedChange={(value) => (settings.codeLineNumbers = value)} />
    {/snippet}
  </PreferenceRow>
</SettingsGroup>

{#if dialog === "chat_open_mode"}
  <SelectDialog
    title={t("CHAT_OPEN_MODE")}
    options={openModes}
    selected={settings.chatOpenMode}
    onSelect={(value) => chooseOpenMode(value as ChatOpenMode)}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "chat_terminal_screen"}
  <SelectDialog
    title={t("CHAT_TERMINAL_SCREEN")}
    options={screens}
    selected={settings.chatTerminalScreen}
    onSelect={(value) => (settings.chatTerminalScreen = value as ChatTerminalScreen)}
    onDismiss={() => (dialog = null)}
  />
{/if}
