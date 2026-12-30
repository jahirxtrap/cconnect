import { followActivity, type ChatActivity } from "$lib/data/chatList.svelte";
import { backend, profileKey } from "$lib/services/backend.svelte";
import { tabs, type Tab } from "./tabs.svelte";

export const runningTabs = (): Tab[] => tabs.list.filter((tab) => tabs.running(tab));

const activityFor = (key: string): ChatActivity => {
  const own = tabs.list.filter((tab) => profileKey(backend.find(tab.environmentId)) === key);
  const models = own.map((tab) => tabs.liveState(tab.id)?.modelName).filter((name): name is string => !!name);
  return {
    chats: own.length,
    working: own.filter((tab) => tabs.running(tab)).length,
    models: [...new Set(models)],
    open: own.flatMap((tab) => tab.sessionId ?? []),
  };
};

export const reportActivity = () => followActivity(activityFor);
