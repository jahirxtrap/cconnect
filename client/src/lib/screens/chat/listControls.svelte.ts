import { settings } from "$lib/data/settings.svelte";
import { agentTabs } from "$lib/screens/agents/agentTabs.svelte";
import { backend } from "$lib/services/backend.svelte";
import { ChatListEdits } from "./chatListEdits.svelte";
import { panes } from "./panes.svelte";
import type { ChatState } from "./state.svelte";

class ListControls {
  readonly edits = new ChatListEdits(() => panes.listChat);
  organizingAgents = $state<ChatState | null>(null);

  readonly agents = $derived(panes.list.kind === "agents");
  readonly agentTab = $derived(this.agents ? agentTabs.activeIn(panes.list.role) : null);
  readonly chat = $derived<ChatState | null>(this.agents ? agentTabs.usableState(this.agentTab) : panes.listChat);

  readonly environmentId = $derived(
    this.agents ? (this.agentTab?.environmentId ?? backend.activeId) : panes.listChat.environmentId,
  );

  readonly organizable = $derived(
    this.agents
      ? !!this.chat && !this.chat.historyUnavailable && !settings.lockedProject
      : !panes.listChat.historyUnavailable,
  );

  selectEnvironment(id: string) {
    if (!this.agents) {
      panes.listChat.selectEnvironment(id);
      return;
    }
    if (this.agentTab) agentTabs.setEnvironment(this.agentTab, id);
    else backend.select(id);
    panes.syncEnvironment();
  }

  selectProject(projectKey: string | null) {
    if (!this.agents) panes.listChat.selectHistoryProject(projectKey);
    else if (this.chat) agentTabs.selectProject(this.chat, projectKey);
  }

  organize() {
    if (!this.agents) this.edits.organizing = true;
    else if (this.chat) this.organizingAgents = this.chat;
  }
}

export const listControls = new ListControls();
