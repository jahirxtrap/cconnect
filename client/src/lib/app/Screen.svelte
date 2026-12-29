<script lang="ts">
  import type { Snippet } from "svelte";
  import type { Refresh } from "$lib/data/refresh.svelte";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import PullToRefresh from "$lib/ui/PullToRefresh.svelte";
  import { navigation } from "./navigation.svelte";

  interface Props {
    title: string;
    subtitle?: string | null;
    refresh?: Refresh;
    memory?: string | null;
    actions?: Snippet;
    toolbar?: Snippet;
    children?: Snippet;
  }

  const {
    title,
    subtitle,
    refresh,
    memory = null,
    actions,
    toolbar,
    children,
  }: Props = $props();
</script>

<div class="flex h-full flex-col">
  <AppTopBar {title} {subtitle} {actions} onBack={() => navigation.back()} />
  {@render toolbar?.()}
  <PullToRefresh {refresh} {memory}>
    {@render children?.()}
  </PullToRefresh>
</div>
