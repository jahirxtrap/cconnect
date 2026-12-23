<script lang="ts">
  import ChatStatusDot, { marksActivity } from "$lib/screens/chat/ChatStatusDot.svelte";
  import AgentIcon from "./AgentIcon.svelte";
  import { agentTabs } from "./agentTabs.svelte";

  interface Props {
    id: string;
    size: number;
  }

  const { id, size }: Props = $props();

  const activity = $derived(agentTabs.activityOf(id));
</script>

<span class="flex shrink-0 items-center justify-center" style="width: {size}px; height: {size}px">
  {#if marksActivity(activity)}
    <ChatStatusDot {activity} />
  {:else}
    <AgentIcon url={agentTabs.iconOf(id)} {size} class="shrink-0" />
  {/if}
</span>
