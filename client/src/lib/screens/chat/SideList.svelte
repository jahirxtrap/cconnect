<script lang="ts">
  import Menu from "@lucide/svelte/icons/menu";
  import PanelLeftClose from "@lucide/svelte/icons/panel-left-close";
  import SquarePen from "@lucide/svelte/icons/square-pen";
  import type { Snippet } from "svelte";
  import ScreenBar from "$lib/app/ScreenBar.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { can } from "$lib/platform/appWindow";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import EnvironmentSelector from "./EnvironmentSelector.svelte";
  import { listControls } from "./listControls.svelte";
  import PanelMenuItems from "./PanelMenuItems.svelte";

  interface Props {
    onNewChat: () => void;
    drawerMode: boolean;
    onClose: (() => void) | null;
    children: Snippet;
  }

  const { onNewChat, drawerMode, onClose, children }: Props = $props();
</script>

<div class="flex h-full min-h-0 flex-col gap-1 pt-2.5 pb-2">
  <div class="mb-1 flex shrink-0 items-center px-2">
    <EnvironmentSelector
      class="flex-1"
      selected={listControls.environmentId}
      onSelect={(id) => listControls.selectEnvironment(id)}
    />
    <TooltipIconButton label={t("NEW_CHAT")} onclick={onNewChat}>
      <SquarePen />
    </TooltipIconButton>
    {#if onClose}
      {#snippet panelMenu()}
        <PanelMenuItems side="left" open onToggle={onClose} />
      {/snippet}
      <TooltipIconButton label={t("MENU")} shortcut="panel.left" onclick={onClose} menu={drawerMode ? undefined : panelMenu}>
        {#if drawerMode}
          <Menu />
        {:else}
          <PanelLeftClose />
        {/if}
      </TooltipIconButton>
    {/if}
  </div>

  {@render children()}

  {#if can.routes}
    <div class="flex shrink-0 items-center px-2 pt-1.5">
      <ScreenBar />
    </div>
  {/if}
</div>
