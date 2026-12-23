<script lang="ts">
  import { sessionColorOf } from "$lib/design/sessionColors";
  import ChatStatusDot from "./ChatStatusDot.svelte";
  import { tabs } from "./tabs.svelte";

  interface Props {
    id: string;
  }

  const { id }: Props = $props();

  const tab = $derived(tabs.list.find((item) => item.id === id) ?? null);
  const listed = $derived(tab ? tabs.listed(tab) : null);
</script>

<ChatStatusDot
  activity={listed?.activity ?? null}
  resident={listed?.resident}
  color={sessionColorOf(tab?.color ?? null) ?? null}
/>
