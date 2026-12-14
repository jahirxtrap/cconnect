import { FORKING_ACTIVITY, sessionInfo, sessionLabel, type SessionInfo } from "$lib/data/models";
import { pendingForks } from "$lib/data/pendingForks.svelte";
import { MILLIS_PER_SECOND } from "$lib/data/time";
import { t } from "$lib/i18n/index.svelte";
import { floatNotice } from "$lib/ui/floatNotice.svelte";
import { panes } from "./panes.svelte";
import type { ChatState } from "./state.svelte";
import { tabs } from "./tabs.svelte";

const BUSY = 409;
const MISSING = 404;
const PENDING_PREFIX = "fork:";

const failureText = (status: number, label: string): string =>
  t(status === BUSY ? "CHAT_FORK_BUSY" : status === MISSING ? "CHAT_FORK_MISSING" : "CHAT_FORK_FAILED", label);

/** Shows the fork at once as a pending row and tab, which become the copy or go away on failure. */
export const startFork = async (
  chat: ChatState,
  source: SessionInfo,
  upTo: string | null,
  open: (session: SessionInfo) => void,
  onForked: ((forked: ChatState) => void) | null = null,
) => {
  const label = sessionLabel(source);
  const fork = { id: `${PENDING_PREFIX}${crypto.randomUUID()}`, title: t("CHAT_FORK_TITLE", label) };
  const list = chat.list;
  pendingForks.add(fork);
  const pending = sessionInfo({
    sessionId: fork.id,
    projectKey: source.projectKey,
    path: source.path,
    title: fork.title,
    color: source.color,
    lastActive: Date.now() / MILLIS_PER_SECOND,
    activity: FORKING_ACTIVITY,
  });
  list?.upsertSession(pending, true);
  open(pending);
  const tab = tabs.list.find((item) => item.sessionId === fork.id);
  if (tab) tabs.stateFor(tab);
  const outcome = await chat.fork(source, fork.title, upTo);
  pendingForks.remove(fork.id);
  list?.removeSession(fork.id);
  const waiting = tabs.list.filter((item) => tabs.liveState(item.id)?.forkPending?.id === fork.id);
  const forked = outcome.session;
  if (!forked) {
    for (const item of waiting) panes.close(item.id);
    floatNotice.tell(failureText(outcome.status, label));
    return;
  }
  list?.upsertSession(forked, true);
  for (const item of waiting) {
    const state = tabs.liveState(item.id);
    state?.openSession(forked);
    if (state && item.id === tab?.id) onForked?.(state);
  }
};
