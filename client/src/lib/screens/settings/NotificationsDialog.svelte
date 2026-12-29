<script lang="ts">
  import { settings } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { desktop } from "$lib/platform/desktop.svelte";
  import { notifier } from "$lib/services/notifier.svelte";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import SectionHeader from "$lib/ui/SectionHeader.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";

  interface Props {
    onDismiss: () => void;
  }

  const { onDismiss }: Props = $props();
</script>

<CompactDialog title={t("NOTIFICATIONS")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CLOSE")}</Button>
  {/snippet}

  <div>
    {#if !notifier.granted}
      <div class="pb-3">
        <p class="text-body-sm text-on-surface-variant">{t("NOTIFICATIONS_DISABLED_HINT")}</p>
        <ActionButton
          class="mt-2.5 w-full"
          text={t("ENABLE_NOTIFICATIONS")}
          onclick={() => void notifier.requestPermission()}
        />
      </div>
    {/if}
    <div>
      <SectionHeader label={t("CHATS")} />
      <SwitchRow
        title={t("NOTIFY_INTERACTION")}
        summary={t("NOTIFY_INTERACTION_SUMMARY")}
        checked={settings.notifyInteraction}
        enabled={notifier.granted}
        onChange={(value) => (settings.notifyInteraction = value)}
      />
      <SwitchRow
        title={t("NOTIFY_TASK_DONE")}
        summary={t("NOTIFY_TASK_DONE_SUMMARY")}
        checked={settings.notifyTaskDone}
        enabled={notifier.granted}
        onChange={(value) => (settings.notifyTaskDone = value)}
      />
      <SwitchRow
        title={t("NOTIFY_CLAUDE")}
        summary={t("NOTIFY_CLAUDE_SUMMARY")}
        checked={settings.notifyClaude}
        onChange={(value) => (settings.notifyClaude = value)}
      />
      <SwitchRow
        title={t("NOTIFY_MODS")}
        summary={t("NOTIFY_MODS_SUMMARY")}
        checked={settings.notifyMods}
        onChange={(value) => (settings.notifyMods = value)}
      />
      <SectionHeader label={t("SERVER_BATTERY")} />
      <SwitchRow
        title={t("NOTIFY_BATTERY")}
        summary={t("NOTIFY_BATTERY_SUMMARY")}
        checked={settings.notifyBattery}
        enabled={notifier.granted}
        onChange={(value) => (settings.notifyBattery = value)}
      />
      <SwitchRow
        title={t("NOTIFY_UNPLUGGED")}
        summary={t("NOTIFY_UNPLUGGED_SUMMARY")}
        checked={settings.notifyUnplugged}
        enabled={notifier.granted}
        onChange={(value) => (settings.notifyUnplugged = value)}
      />
      <SwitchRow
        title={t("BATTERY_BORDER")}
        summary={t("BATTERY_BORDER_SUMMARY")}
        checked={settings.batteryBorder}
        onChange={(value) => (settings.batteryBorder = value)}
      />
      {#if desktop.ownTitleBar}
        <SwitchRow
          title={t("BATTERY_INDICATOR")}
          summary={t("BATTERY_INDICATOR_SUMMARY")}
          checked={settings.batteryIndicator}
          onChange={(value) => (settings.batteryIndicator = value)}
        />
      {/if}
    </div>
  </div>
</CompactDialog>
