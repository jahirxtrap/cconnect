<script lang="ts">
  import ArrowLeft from "@lucide/svelte/icons/arrow-left";
  import type { Snippet } from "svelte";
  import type { Refresh } from "$lib/data/refresh.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import PullToRefresh from "$lib/ui/PullToRefresh.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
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
  <AppTopBar {title} {subtitle} {actions}>
    {#snippet navigationIcon()}
      <TooltipIconButton label={t("BACK")} onclick={() => navigation.back()}>
        <ArrowLeft />
      </TooltipIconButton>
    {/snippet}
  </AppTopBar>
  {@render toolbar?.()}
  <PullToRefresh {refresh} {memory}>
    {@render children?.()}
  </PullToRefresh>
</div>
