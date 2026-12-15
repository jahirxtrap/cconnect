<script lang="ts">
  import SquarePen from "@lucide/svelte/icons/square-pen";
  import { t } from "$lib/i18n/index.svelte";
  import { can } from "$lib/platform/appWindow";
  import { companion, COMPANION_RETURN_ICON } from "$lib/platform/companion.svelte";
  import { desktop } from "$lib/platform/desktop.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import AgentTabSwitcher from "$lib/screens/agents/AgentTabSwitcher.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import ChatTabSwitcher from "./ChatTabSwitcher.svelte";
  import PaneActions from "./PaneActions.svelte";
  import type { PaneRole } from "./tabs.svelte";

  interface Props {
    agent: boolean;
    primary: boolean;
    pane: PaneRole;
    onNew: () => void;
  }

  const { agent, primary, pane, onNew }: Props = $props();
</script>

{#if layout.mobile && primary}
  {#if agent}
    <AgentTabSwitcher role={pane} />
  {:else}
    <ChatTabSwitcher />
  {/if}
  <PaneActions />
{/if}
<TooltipIconButton label={t("NEW_CHAT")} onclick={onNew}>
  <SquarePen />
</TooltipIconButton>
{#if can.returns && !desktop.titleBar}
  <TooltipIconButton label={t("OPEN_APP", t("APP_NAME"))} onclick={() => void companion.openMain()}>
    <COMPANION_RETURN_ICON />
  </TooltipIconButton>
{/if}
