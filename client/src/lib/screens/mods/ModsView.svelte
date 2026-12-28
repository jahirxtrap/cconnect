<script lang="ts">
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical";
  import Maximize2 from "@lucide/svelte/icons/maximize-2";
  import RotateCw from "@lucide/svelte/icons/rotate-cw";
  import Settings from "@lucide/svelte/icons/settings";
  import SquareSlash from "@lucide/svelte/icons/square-slash";
  import { untrack } from "svelte";
  import { navigation } from "$lib/app/navigation.svelte";
  import { screenFor } from "$lib/app/screens";
  import { FULL_SEAT, type ModCommand } from "$lib/data/modModels";
  import { paneFocus } from "$lib/data/paneFocus.svelte";
  import { tabByDigit } from "$lib/data/tabOpeners";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { useTabShortcuts } from "$lib/platform/useShortcut.svelte";
  import { commandText, takesArguments } from "$lib/services/capabilitiesApi";
  import { pluginKey, type Plugin } from "$lib/services/claudeApi";
  import PluginOptionsDialog from "$lib/screens/claude/PluginOptionsDialog.svelte";
  import PluginReloadDialog from "$lib/screens/claude/PluginReloadDialog.svelte";
  import type { ChatState } from "$lib/screens/chat/state.svelte";
  import PaneHeader from "$lib/screens/chat/PaneHeader.svelte";
  import { panes } from "$lib/screens/chat/panes.svelte";
  import { paneRole } from "$lib/screens/chat/paneSurface";
  import { provideServer } from "$lib/services/serverContext";
  import TabStrip from "$lib/screens/chat/TabStrip.svelte";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import ServerUnavailable from "$lib/ui/ServerUnavailable.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import MenuSub from "$lib/ui/MenuSub.svelte";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import ModPaneBody from "./ModPaneBody.svelte";
  import ModsOptionsDialog from "./ModsOptionsDialog.svelte";

  interface Props {
    chat: ChatState;
  }

  const { chat }: Props = $props();

  const MODS_ICON = screenFor("mods").icon;

  provideServer(() => chat.environment);

  let menu = $state(false);
  let installed = $state<Plugin[]>([]);
  let optionsFor = $state<Plugin | null>(null);
  let listing = $state(false);
  let reloadHeld = $state(false);

  const MISSING = {
    off: { text: "MOD_PANES_OFF", setting: "mod_surfaces" },
    needs_persistent: { text: "MOD_PANES_NEED_PERSISTENT", setting: "persistent_sessions" },
  } as const;

  const mods = $derived(chat.mods);
  const offline = $derived(chat.link === "disconnected");
  const loading = $derived(chat.modsState === "loading" || chat.transcriptLoading);
  const missing = $derived(
    chat.modsState === "off" || chat.modsState === "needs_persistent" ? MISSING[chat.modsState] : null,
  );
  const pane = $derived(mods.shown);
  const commands = $derived(mods.state.commands);
  const tabs = $derived(mods.state.panes.map((entry) => ({ id: entry.id, title: entry.title })));
  const role = paneRole() ?? "right";
  const focused = $derived(panes.focused === role);
  const owners = $derived([...new Set(mods.state.panes.flatMap((entry) => entry.plugin ?? []))].sort().join(" "));
  const configurable = $derived(
    installed.find((plugin) => plugin.enabled && plugin.options && plugin.name === pane?.plugin) ?? null,
  );

  $effect(() => {
    if (!owners) return;
    let live = true;
    void chat.claude.extensions().then((found) => {
      if (live && found) installed = found.plugins;
    });
    return () => {
      live = false;
    };
  });

  const reloadPlugins = async () => {
    if (await chat.claude.reloadPlugins(false)) reloadHeld = true;
  };

  const pick = (command: ModCommand) => {
    if (!takesArguments(command)) {
      chat.submitText(commandText(command));
      return;
    }
    chat.pendingInput = commandText(command);
    if (layout.mobile) panes.setOpen(false);
  };

  let view = $state<HTMLElement | null>(null);

  const step = (by: number) => {
    const list = mods.state.panes;
    if (list.length < 2 || !pane) return;
    const at = list.findIndex((entry) => entry.id === pane.id);
    mods.act("show", { id: list[(at + by + list.length) % list.length].id });
  };

  useTabShortcuts("mods", {
    close: () => {
      if (pane) mods.act("close", { id: pane.id });
    },
    step,
    pick: (digit) => {
      const picked = tabByDigit(tabs, digit);
      if (picked) mods.act("show", { id: picked.id });
    },
  });

  const focusSite = () => view?.querySelector<HTMLElement>("[data-mod-site]")?.focus({ preventScroll: true });

  $effect(() => paneFocus.register("mods", focusSite));

  $effect(() => {
    if (!pane || mods.raised !== pane.id) return;
    untrack(() => {
      mods.raised = null;
      focusSite();
    });
  });
</script>

{#snippet settingsAction()}
  <ActionButton text={t("SETTINGS")} onclick={() => navigation.openSettings(missing?.setting)} />
{/snippet}

{#snippet moreMenu()}
  <PopupMenu open={menu} label={t("MORE_OPTIONS")} onOpenChange={(open) => (menu = open)}>
    {#snippet triggerChild(props)}
      <TooltipIconButton label={t("MORE_OPTIONS")} {...props}>
        <EllipsisVertical />
      </TooltipIconButton>
    {/snippet}
    {#if commands.length}
      <MenuSub icon={SquareSlash} text={t("COMMANDS")}>
        {#each commands as command (`${command.plugin}:${command.name}`)}
          <MenuItem
            text="/{command.name}"
            description={command.description || command.plugin}
            onclick={() => pick(command)}
          />
        {/each}
      </MenuSub>
    {/if}
    <MenuItem icon={RotateCw} text={t("RELOAD_PLUGINS")} onclick={() => void reloadPlugins()} />
    <MenuItem icon={Settings} text={t("MODS_OPTIONS")} onclick={() => (listing = true)} />
  </PopupMenu>
{/snippet}

{#snippet trailing()}
  {#if pane?.placement === FULL_SEAT && mods.full !== pane.id}
    {const id = $derived(pane.id)}
    <TooltipIconButton label={t("EXPAND")} onclick={() => mods.enterFull(id)}>
      <Maximize2 />
    </TooltipIconButton>
  {/if}
  {#if configurable}
    {const plugin = $derived(configurable)}
    <TooltipIconButton label={t("MOD_OPTIONS", plugin.name)} onclick={() => (optionsFor = plugin)}>
      <Settings />
    </TooltipIconButton>
  {/if}
  {@render moreMenu()}
{/snippet}

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div bind:this={view} class="flex min-h-0 flex-1 flex-col" onpointerdowncapture={() => paneFocus.set("mods")}>
{#if tabs.length}
  <TabStrip
    items={tabs}
    activeId={pane?.id ?? null}
    onSelect={(id) => mods.act("show", { id })}
    onClose={(id) => mods.act("close", { id })}
    emptyTitle={t("MODS")}
    dot={false}
    sub
    {focused}
    {trailing}
  />
{:else}
  <PaneHeader title={t("MODS")} actions={missing ? undefined : moreMenu} />
{/if}

{#if offline}
  <ServerUnavailable class="min-h-0 flex-1" />
{:else if loading}
  <CenteredProgress class="min-h-0 flex-1" />
{:else if missing}
  <EmptyState
    icon={MODS_ICON}
    text={t(missing.text)}
    class="min-h-0 flex-1"
    action={navigation.reaches("/settings") ? settingsAction : undefined}
  />
{:else if !mods.state.surface}
  <EmptyState icon={MODS_ICON} text={t("MOD_PANES_IDLE")} class="min-h-0 flex-1" />
{:else if !pane}
  <EmptyState icon={MODS_ICON} text={t("MOD_PANES_EMPTY")} class="min-h-0 flex-1" />
{:else if mods.full !== pane.id}
  {#key pane.id}
    <ModPaneBody {mods} {pane} onEscape={pane.closeOnEscape ? () => mods.act("close", { id: pane.id }) : null} />
  {/key}
{/if}
</div>

{#if optionsFor}
  {const plugin = $derived(optionsFor)}
  <PluginOptionsDialog
    api={chat.claude}
    plugin={pluginKey(plugin)}
    title={plugin.name}
    onDismiss={() => (optionsFor = null)}
  />
{/if}

{#if listing}
  <ModsOptionsDialog api={chat.claude} onDismiss={() => (listing = false)} />
{/if}

{#if reloadHeld}
  <PluginReloadDialog api={chat.claude} onDismiss={() => (reloadHeld = false)} />
{/if}
