<script lang="ts">
  import BatteryCharging from "@lucide/svelte/icons/battery-charging";
  import Bell from "@lucide/svelte/icons/bell";
  import Globe from "@lucide/svelte/icons/globe";
  import Keyboard from "@lucide/svelte/icons/keyboard";
  import Minimize2 from "@lucide/svelte/icons/minimize-2";
  import Volume2 from "@lucide/svelte/icons/volume-2";
  import { settings } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { isDesktop } from "$lib/platform";
  import { androidBackground } from "$lib/platform/androidBackground";
  import { speech } from "$lib/platform/speech.svelte";
  import { onWake } from "$lib/platform/wake";
  import { deviceBrowsing } from "$lib/screens/browser/deviceEngine";
  import CompactSwitch from "$lib/ui/CompactSwitch.svelte";
  import DiscordIcon from "$lib/ui/DiscordIcon.svelte";
  import PreferenceRow from "$lib/ui/PreferenceRow.svelte";
  import SettingsGroup from "$lib/ui/SettingsGroup.svelte";
  import { COMPANION_ICON } from "$lib/platform/companion.svelte";
  import BrowserDialog from "./BrowserDialog.svelte";
  import CompanionDialog from "./CompanionDialog.svelte";
  import DiscordDialog from "./DiscordDialog.svelte";
  import NotificationsDialog from "./NotificationsDialog.svelte";
  import { rowHint, type SettingsDialog } from "./settingsIndex";
  import { companionSettings } from "./settingsValues";
  import ShortcutsDialog from "./ShortcutsDialog.svelte";
  import SpeechDialog from "./SpeechDialog.svelte";
  import { useSettingsDialog } from "./useSettingsDialog.svelte";

  let dialog = $state<SettingsDialog | null>(null);
  let batteryIgnored = $state(androidBackground()?.batteryOptimizationIgnored() ?? false);

  useSettingsDialog("device", (opened) => (dialog = opened));

  $effect(() => {
    const bridge = androidBackground();
    if (!bridge) return;
    return onWake(() => (batteryIgnored = bridge.batteryOptimizationIgnored()));
  });
</script>

<SettingsGroup label={t("SETTINGS_DEVICE")}>
  <PreferenceRow
    icon={Bell}
    title={t("NOTIFICATIONS")}
    summary={rowHint("notifications")}
    onclick={() => (dialog = "notifications")}
  />
  {#if androidBackground()}
    <PreferenceRow
      icon={BatteryCharging}
      title={t("BATTERY_OPTIMIZATION")}
      summary={t("BATTERY_OPTIMIZATION_SUMMARY")}
      onclick={() => androidBackground()?.requestIgnoreBatteryOptimization()}
    >
      {#snippet trailing()}
        <CompactSwitch
          checked={batteryIgnored}
          onCheckedChange={() => androidBackground()?.requestIgnoreBatteryOptimization()}
        />
      {/snippet}
    </PreferenceRow>
  {/if}
  {#if isDesktop}
    <PreferenceRow
      icon={Minimize2}
      title={t("MINIMIZE_TO_TRAY")}
      summary={rowHint("tray")}
      onclick={() => (settings.minimizeToTray = !settings.minimizeToTray)}
    >
      {#snippet trailing()}
        <CompactSwitch checked={settings.minimizeToTray} onCheckedChange={(value) => (settings.minimizeToTray = value)} />
      {/snippet}
    </PreferenceRow>
  {/if}
  {#if companionSettings()}
    <PreferenceRow icon={COMPANION_ICON} title={t("COMPANION")} summary={rowHint("companion")} onclick={() => (dialog = "companion")} />
  {/if}
  <PreferenceRow icon={Keyboard} title={t("SHORTCUTS")} summary={rowHint("shortcuts")} onclick={() => (dialog = "shortcuts")} />
  {#if deviceBrowsing}
    <PreferenceRow icon={Globe} title={t("BROWSER")} summary={rowHint("browser")} onclick={() => (dialog = "browser")} />
  {/if}
  {#if isDesktop}
    <PreferenceRow
      icon={DiscordIcon}
      title={t("DISCORD_PRESENCE")}
      summary={rowHint("discord")}
      onclick={() => (dialog = "discord")}
    />
  {/if}
  {#if speech.available}
    <PreferenceRow icon={Volume2} title={t("SPEECH")} summary={rowHint("speech")} onclick={() => (dialog = "speech")} />
  {/if}
</SettingsGroup>

{#if dialog === "notifications"}
  <NotificationsDialog onDismiss={() => (dialog = null)} />
{:else if dialog === "shortcuts"}
  <ShortcutsDialog onDismiss={() => (dialog = null)} />
{:else if dialog === "browser"}
  <BrowserDialog onDismiss={() => (dialog = null)} />
{:else if dialog === "discord"}
  <DiscordDialog onDismiss={() => (dialog = null)} />
{:else if dialog === "companion"}
  <CompanionDialog onDismiss={() => (dialog = null)} />
{:else if dialog === "speech"}
  <SpeechDialog onDismiss={() => (dialog = null)} />
{/if}
