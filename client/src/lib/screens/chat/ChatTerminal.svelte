<script lang="ts">
  import type { Snippet } from "svelte";
  import { chatTerminals } from "$lib/data/chatTerminals.svelte";
  import SessionTerminal from "./SessionTerminal.svelte";
  import { tabs, type Tab } from "./tabs.svelte";

  interface Props {
    tab: Tab;
    focused: boolean;
    primary?: boolean;
    navigationIcon?: Snippet;
  }

  const { tab, focused, primary = false, navigationIcon }: Props = $props();

  const layers = $derived(
    tabs.list
      .filter((item) => item.pane === tab.pane && (item.id === tab.id || chatTerminals.of(item.id)))
      .map((item) => ({ id: item.id, chat: tabs.stateFor(item) })),
  );
</script>

<SessionTerminal {tab} chat={tabs.stateFor(tab)} {layers} {focused} {primary} {navigationIcon} />
