<script lang="ts">
  import CalendarDays from "@lucide/svelte/icons/calendar-days";
  import Clock from "@lucide/svelte/icons/clock";
  import ExternalLink from "@lucide/svelte/icons/external-link";
  import Fullscreen from "@lucide/svelte/icons/fullscreen";
  import History from "@lucide/svelte/icons/history";
  import ListOrdered from "@lucide/svelte/icons/list-ordered";
  import Puzzle from "@lucide/svelte/icons/puzzle";
  import Timer from "@lucide/svelte/icons/timer";
  import UnfoldHorizontal from "@lucide/svelte/icons/unfold-horizontal";
  import { CHAT_VIEW } from "$lib/app/screens";
  import { chatTerminals } from "$lib/data/chatTerminals.svelte";
  import { OPEN_PLACES, settings, type ChatOpenMode, type ChatTerminalScreen } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { agentTabs } from "$lib/screens/agents/agentTabs.svelte";
  import { tabs } from "$lib/screens/chat/tabs.svelte";
  import { OPEN_PLACE_LOOK } from "$lib/ui/openPlaces";
  import PreferenceRow from "$lib/ui/PreferenceRow.svelte";
  import SegmentedButtons from "$lib/ui/SegmentedButtons.svelte";
  import SelectDialog from "$lib/ui/SelectDialog.svelte";
  import SettingsGroup from "$lib/ui/SettingsGroup.svelte";
  import { rowHint, type SettingsDialog } from "./settingsIndex";
  import { chatOpenModeOptions, chatTerminalScreenOptions, openFilesOptions } from "./settingsValues";
  import { useSettingsDialog } from "./useSettingsDialog.svelte";

  const MOBILE_ROWS: readonly SettingsDialog[] = ["chat_open_mode", "chat_terminal_screen"];

  let dialog = $state<SettingsDialog | null>(null);

  const openModes = $derived(chatOpenModeOptions());
  const places = $derived(openFilesOptions());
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
    checked={settings.showTimestamps}
    onclick={() => (settings.showTimestamps = !settings.showTimestamps)}
  />
  {#if settings.showTimestamps}
    <PreferenceRow
      icon={CalendarDays}
      title={t("SHOW_SCROLL_DATE")}
      summary={rowHint("scroll_date")}
      checked={settings.showScrollDate}
      onclick={() => (settings.showScrollDate = !settings.showScrollDate)}
    />
  {/if}
  <PreferenceRow
    icon={Timer}
    title={t("SHOW_ELAPSED_TIME")}
    summary={rowHint("elapsed_time")}
    checked={settings.showElapsedTime}
    onclick={() => (settings.showElapsedTime = !settings.showElapsedTime)}
  />
  <PreferenceRow
    icon={History}
    title={t("SHOW_LAST_USED")}
    summary={rowHint("last_used")}
    checked={settings.showLastUsed}
    onclick={() => (settings.showLastUsed = !settings.showLastUsed)}
  />
  {#if !layout.mobile}
    <PreferenceRow
      icon={UnfoldHorizontal}
      title={t("CHAT_FULL_WIDTH")}
      summary={rowHint("chat_width")}
      flash={highlight.is("chat_width")}
      checked={settings.chatFullWidth}
      onclick={() => (settings.chatFullWidth = !settings.chatFullWidth)}
    />
  {/if}
  <PreferenceRow
    icon={ExternalLink}
    title={t("CONFIRM_EXTERNAL_LINKS")}
    summary={rowHint("external_links")}
    checked={settings.confirmExternalLinks}
    onclick={() => (settings.confirmExternalLinks = !settings.confirmExternalLinks)}
  />
  <PreferenceRow
    icon={Puzzle}
    title={t("MOD_BAND_HANDLE")}
    summary={rowHint("mod_band_handle")}
    checked={settings.modBandHandle}
    onclick={() => (settings.modBandHandle = !settings.modBandHandle)}
  />
</SettingsGroup>

<SettingsGroup label={t("FILES")}>
  {#if !layout.mobile}
    <PreferenceRow icon={OPEN_PLACE_LOOK.beside.icon} title={t("OPEN_FILES")} summary={rowHint("open_files")} flash={highlight.is("open_files")}>
      {#snippet trailing()}
        <SegmentedButtons
          options={places.map((option) => option.label)}
          selected={places.findIndex((option) => option.value === settings.openFiles)}
          onSelect={(index) => (settings.openFiles = OPEN_PLACES[index])}
          shortcuts={false}
        />
      {/snippet}
    </PreferenceRow>
  {/if}
  <PreferenceRow
    icon={ListOrdered}
    title={t("LINE_NUMBERS")}
    summary={rowHint("line_numbers")}
    checked={settings.codeLineNumbers}
    onclick={() => (settings.codeLineNumbers = !settings.codeLineNumbers)}
  />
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
