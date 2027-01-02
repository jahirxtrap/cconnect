import { BACKGROUND_ACTIVITY, FORKING_ACTIVITY, PERSISTENT_ACTIVITY, RENAMING_ACTIVITY } from "$lib/data/models";
import { t } from "$lib/i18n/index.svelte";

export interface StatusLook {
  dot: string;
  spinner: boolean;
  text: string;
  tone?: string;
  ring?: boolean;
}

export const SPINNER_TONES: Record<string, string> = {
  [RENAMING_ACTIVITY]: "text-purple",
  compacting: "text-blue",
  retrying: "text-yellow",
  working: "text-accent",
  [BACKGROUND_ACTIVITY]: "text-gray",
  [FORKING_ACTIVITY]: "text-cyan",
};

export const WAITING_TURN = "waiting";

export type Running = boolean | typeof BACKGROUND_ACTIVITY | typeof WAITING_TURN;

export const runningTone = (running: Running): string =>
  SPINNER_TONES[running === BACKGROUND_ACTIVITY ? BACKGROUND_ACTIVITY : "working"];

const spinning = (activity: string, text: string): StatusLook => ({ dot: "bg-gray", spinner: true, tone: SPINNER_TONES[activity], text });

export const activityLook = (activity: string | null | undefined, named: string): StatusLook => {
  if (activity === "waiting") return { dot: "bg-orange", spinner: false, text: t("WAITING_USER") };
  if (activity === "compacting") return spinning(activity, t("COMPACTING"));
  if (activity === FORKING_ACTIVITY) return spinning(activity, t("FORKING"));
  if (activity === RENAMING_ACTIVITY) return spinning(activity, t("RENAMING"));
  if (activity === "retrying" || activity === "working" || activity === BACKGROUND_ACTIVITY) return spinning(activity, t("WORKING"));
  if (activity === "failed") return { dot: "bg-red", spinner: false, text: named };
  if (activity === PERSISTENT_ACTIVITY) return { dot: "bg-green", spinner: false, text: named, ring: true };
  return { dot: "bg-green", spinner: false, text: named };
};
