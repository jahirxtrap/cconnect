import { rooted } from "$lib/data/rooted.svelte";
import { ChatState, type ChatContext } from "./state.svelte";

export interface HeldChat {
  chat: ChatState;
  stop: () => void;
}

export const holdChat = (
  held: Map<string, HeldChat>,
  id: string,
  context: Omit<ChatContext, "tabId">,
  watch: (chat: ChatState) => void,
): ChatState => {
  const existing = held.get(id);
  if (existing) return existing.chat;
  const { value: chat, stop } = rooted(() => {
    const created = new ChatState({ ...context, tabId: id });
    watch(created);
    return created;
  });
  held.set(id, { chat, stop });
  return chat;
};

export const releaseChat = (held: Map<string, HeldChat>, id: string) => {
  const entry = held.get(id);
  if (!entry) return;
  held.delete(id);
  entry.stop();
  entry.chat.dispose();
};

export const releaseMissing = (held: Map<string, HeldChat>, kept: { id: string }[]) => {
  const ids = new Set(kept.map((item) => item.id));
  for (const id of [...held.keys()]) if (!ids.has(id)) releaseChat(held, id);
};
