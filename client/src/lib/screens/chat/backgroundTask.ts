import type { BackgroundTask } from "$lib/data/chatModels";
import { commandHeadline } from "$lib/data/commandHeadline";
import { formatDuration, formatTokens, joined } from "$lib/data/format";
import { t } from "$lib/i18n/index.svelte";

export const taskLabel = ({ agentId, description }: BackgroundTask): string =>
  description ? (agentId ? description : commandHeadline(description)) : t("AGENT");

export const taskStat = (task: BackgroundTask): string =>
  joined(task.durationMs !== null && formatDuration(task.durationMs), task.tokens !== null && formatTokens(task.tokens));
