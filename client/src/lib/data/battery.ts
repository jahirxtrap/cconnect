import { formatPercent, formatSeconds, joined } from "./format";
import { settings } from "./settings.svelte";
import type { LimitTone } from "./usageWindows";
import { t } from "$lib/i18n/index.svelte";
import type { BatteryInfo, BatteryLevel, ServerPower } from "$lib/services/systemApi";

const PERCENT = 100;

export interface PowerNotice {
  title: string;
  body: string;
}

export const batteryPercent = (battery: BatteryInfo): string => formatPercent(battery.percent / PERCENT);

export const batteryState = (battery: BatteryInfo): string =>
  battery.plugged
    ? t("BATTERY_PLUGGED")
    : battery.secsLeft !== null
      ? t("BATTERY_REMAINING", formatSeconds(battery.secsLeft))
      : t("BATTERY_ON_BATTERY");

export const batteryTone = (level: BatteryLevel | null): LimitTone =>
  level === "critical" ? "red" : level === "low" ? "orange" : "accent";

export const powerNotice = (before: ServerPower | null, after: ServerPower | null, server: string): PowerNotice | null => {
  if (!before || !after) return null;
  const body = joined(batteryPercent(after), batteryState(after));
  const sinking = after.level !== null && after.level !== before.level && (after.level === "critical" || before.level === null);
  if (settings.notifyBattery && sinking) {
    return { title: t(after.level === "critical" ? "NOTIF_BATTERY_CRITICAL" : "NOTIF_BATTERY_LOW", server), body };
  }
  if (settings.notifyUnplugged && before.plugged && !after.plugged) return { title: t("NOTIF_UNPLUGGED", server), body };
  return null;
};
