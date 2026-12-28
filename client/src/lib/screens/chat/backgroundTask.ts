import type { BackgroundTask, ScheduledPrompt } from "$lib/data/chatModels";
import { commandHeadline } from "$lib/data/commandHeadline";
import { formatDuration, formatTokens, joined } from "$lib/data/format";
import { formatAhead } from "$lib/data/time";
import { t } from "$lib/i18n/index.svelte";

const LABEL_LENGTH = 80;

export const shortLabel = (label: string): string => {
  const line = label.replace(/\s+/g, " ").trim();
  return line.length > LABEL_LENGTH ? `${line.slice(0, LABEL_LENGTH).trimEnd()}…` : line;
};

export const taskLabel = ({ agentId, description }: BackgroundTask): string =>
  description ? (agentId ? description : commandHeadline(description)) : t("AGENT");

export const taskStat = (task: BackgroundTask): string =>
  joined(task.durationMs !== null && formatDuration(task.durationMs), task.tokens !== null && formatTokens(task.tokens));

export const scheduledLabel = ({ text }: ScheduledPrompt): string => text || t("SCHEDULED_LOOP");

export const scheduledStat = ({ at, repeats }: ScheduledPrompt): string =>
  joined(at !== null && formatAhead(at), t(repeats ? "SCHEDULED_REPEATS" : "SCHEDULED_ONCE"));
