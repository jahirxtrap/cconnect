import { PERSISTENT_ACTIVITY } from "$lib/data/models";
import { t } from "$lib/i18n/index.svelte";

export interface StatusLook {
  dot: string;
  spinner: boolean;
  text: string;
  tone?: string;
  ring?: boolean;
}

export const activityLook = (activity: string | null | undefined, named: string): StatusLook => {
  if (activity === "waiting") return { dot: "bg-orange", spinner: false, text: t("WAITING_USER") };
  if (activity === "compacting") return { dot: "bg-gray", spinner: true, tone: "text-blue", text: t("COMPACTING") };
  if (activity === "retrying") return { dot: "bg-gray", spinner: true, tone: "text-yellow", text: t("WORKING") };
  if (activity === "working") return { dot: "bg-gray", spinner: true, text: t("WORKING") };
  if (activity === "failed") return { dot: "bg-red", spinner: false, text: named };
  if (activity === PERSISTENT_ACTIVITY) return { dot: "bg-green", spinner: false, text: named, ring: true };
  return { dot: "bg-green", spinner: false, text: named };
};
