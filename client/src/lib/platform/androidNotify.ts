import { settings } from "$lib/data/settings.svelte";
import { t } from "$lib/i18n/index.svelte";
import { tabs } from "$lib/screens/chat/tabs.svelte";
import { backend, openableIn } from "$lib/services/backend.svelte";
import { AWAITING_TITLES } from "$lib/services/notifier.svelte";
import { nativeNotifications, nativeWatched } from "./androidSocket";

const NAME_SLOT = "{1}";

export const publishNotificationTitles = () => {
  nativeNotifications(
    settings.notifyTaskDone ? t("NOTIF_TASK_DONE", NAME_SLOT) : "",
    JSON.stringify(
      settings.notifyInteraction
        ? Object.fromEntries(Object.entries(AWAITING_TITLES).map(([awaiting, key]) => [awaiting, t(key, NAME_SLOT)]))
        : {},
    ),
    t("CLAUDE"),
    JSON.stringify({
      low: settings.notifyBattery ? t("NOTIF_BATTERY_LOW", NAME_SLOT) : "",
      critical: settings.notifyBattery ? t("NOTIF_BATTERY_CRITICAL", NAME_SLOT) : "",
      unplugged: settings.notifyUnplugged ? t("NOTIF_UNPLUGGED", NAME_SLOT) : "",
    }),
    t("CHATS"),
  );
};

export const silenceNotifications = () => {
  nativeNotifications("", "{}", "", "{}", "");
  nativeWatched([]);
};

export const publishWatchedSessions = () => {
  nativeWatched(
    tabs.list.flatMap((tab) =>
      tab.sessionId && openableIn(backend.find(tab.environmentId), tab.projectKey) ? [tab.sessionId] : [],
    ),
  );
};
