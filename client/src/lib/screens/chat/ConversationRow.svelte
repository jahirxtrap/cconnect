<script lang="ts">
  import AppWindow from "@lucide/svelte/icons/app-window";
  import Copy from "@lucide/svelte/icons/copy";
  import FolderInput from "@lucide/svelte/icons/folder-input";
  import GitFork from "@lucide/svelte/icons/git-fork";
  import Palette from "@lucide/svelte/icons/palette";
  import PanelRight from "@lucide/svelte/icons/panel-right";
  import Pencil from "@lucide/svelte/icons/pencil";
  import Plus from "@lucide/svelte/icons/plus";
  import Power from "@lucide/svelte/icons/power";
  import Sparkles from "@lucide/svelte/icons/sparkles";
  import Tag from "@lucide/svelte/icons/tag";
  import Trash2 from "@lucide/svelte/icons/trash-2";
  import {
    canFork,
    FORKING_ACTIVITY,
    isBusyActivity,
    isPersistentSession,
    projectLabel,
    type ChatCategory,
    type ProjectInfo,
  } from "$lib/data/models";
  import { t } from "$lib/i18n/index.svelte";
  import { isTouch } from "$lib/platform";
  import { copyText } from "$lib/platform/clipboard";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import MenuSub from "$lib/ui/MenuSub.svelte";
  import Pressable from "$lib/ui/Pressable.svelte";
  import RowMenu, { rowMenuYield } from "$lib/ui/RowMenu.svelte";
  import ChatStatusDot from "./ChatStatusDot.svelte";

  interface Props {
    title: string;
    sessionId: string;
    selected: boolean;
    used: string | null;
    color?: string | null;
    activity?: string | null;
    resident?: boolean;
    onOpen: () => void;
    onRename?: (() => void) | null;
    onAutoRename?: (() => void) | null;
    onColor?: (() => void) | null;
    onOpenNewTab?: ((background: boolean) => void) | null;
    onOpenRight?: (() => void) | null;
    onFork?: (() => void) | null;
    onCloseResident?: (() => void) | null;
    onMove?: ((preset: string | null) => void) | null;
    onDelete?: (() => void) | null;
    trash?: boolean;
    categories?: ChatCategory[];
    currentCategoryId?: string | null;
    onPlace?: ((categoryId: string | null) => void) | null;
    onNewCategory?: () => void;
    projects?: ProjectInfo[];
    currentProjectKey?: string | null;
    sortable?: boolean;
  }

  const {
    title,
    sessionId,
    selected,
    used,
    color = null,
    activity = null,
    resident = false,
    onOpen,
    onRename = null,
    onAutoRename = null,
    onColor = null,
    onOpenNewTab = null,
    onOpenRight = null,
    onFork = null,
    onCloseResident = null,
    onMove = null,
    onDelete = null,
    trash = false,
    categories = [],
    currentCategoryId = null,
    onPlace = null,
    onNewCategory = () => {},
    projects = [],
    currentProjectKey = null,
    sortable = false,
  }: Props = $props();

  const busy = $derived(isBusyActivity(activity));
  const forking = $derived(activity === FORKING_ACTIVITY);

  const menuGap = $derived(forking ? "pr-1.5" : used === null ? "pr-9.5" : isTouch ? "pr-8.5" : "pr-1.5");

  const holdMenu = $derived(sortable || forking ? undefined : () => (menu = true));

  let menu = $state(false);
  let pointer = "mouse";

  const run = (action: () => void) => {
    menu = false;
    action();
  };
</script>

<div
  data-press
  class="group relative h-8 rounded-md transition-colors {selected ? 'bg-surface-variant' : 'hover:bg-hover'}"
  onpointerdown={(event) => (pointer = event.pointerType)}
  oncontextmenu={(event) => {
    event.preventDefault();
    if (pointer === "touch" || forking) return;
    menu = true;
  }}
  role="presentation"
>
  <Pressable
    onclick={onOpen}
    onasideclick={onOpenNewTab ? () => onOpenNewTab(true) : undefined}
    onlongclick={holdMenu}
    oncontextmenu={holdMenu}
    hover={false}
    class="flex size-full items-center gap-2 pl-2.5 {menuGap} {selected ? 'text-on-surface' : 'text-on-surface-variant'}"
  >
    <span
      class="flex size-4 shrink-0 items-center justify-center"
      title={activity === "persistent" ? t("PERSISTENT_ALIVE") : undefined}
    >
      <ChatStatusDot {activity} {resident} {color} />
    </span>
    <span class="min-w-0 flex-1 truncate text-body-md">{title}</span>
    {#if !forking && used !== null}
      <span class="min-w-6 shrink-0 text-right text-caption text-faint {rowMenuYield(selected || menu)}">{used}</span>
    {/if}
  </Pressable>
  {#if !forking}
    <div class="absolute top-1 right-1.5 rounded-full">
      <RowMenu open={menu} onOpenChange={(value) => (menu = value)} shown={selected}>
        {#if onRename}
          <MenuItem icon={Pencil} text={t("RENAME")} onclick={() => run(onRename)} />
        {/if}
        {#if onAutoRename}
          <MenuItem icon={Sparkles} text={t("AUTO_RENAME")} onclick={() => run(onAutoRename)} />
        {/if}
        {#if onColor}
          <MenuItem icon={Palette} text={t("CONVERSATION_COLOR")} onclick={() => run(onColor)} />
        {/if}
        {#if onOpenNewTab}
          <MenuItem icon={AppWindow} text={t("OPEN_IN_NEW_TAB")} onclick={() => run(() => onOpenNewTab(false))} />
        {/if}
        {#if onOpenRight}
          <MenuItem icon={PanelRight} text={t("OPEN_IN_RIGHT_PANE")} onclick={() => run(onOpenRight)} />
        {/if}
        {#if onFork}
          <MenuItem icon={GitFork} text={t("CHAT_FORK")} enabled={canFork(activity ?? null)} onclick={() => run(onFork)} />
        {/if}
        {#if onCloseResident && isPersistentSession(activity, resident)}
          <MenuItem icon={Power} text={t("PERSISTENT_CLOSE")} onclick={() => run(onCloseResident)} />
        {/if}
        {#if onPlace}
          <MenuSub icon={Tag} text={t("CATEGORY")}>
            {#snippet footer()}
              <MenuItem icon={Plus} text={t("ADD_CATEGORY")} onclick={() => run(onNewCategory)} />
            {/snippet}
            {#if categories.length}
              <MenuItem
                text={t("NO_CATEGORY")}
                selected={currentCategoryId === null}
                onclick={() => run(() => onPlace(null))}
              />
              {#each categories as category (category.id)}
                <MenuItem
                  text={category.name}
                  selected={currentCategoryId === category.id}
                  onclick={() => run(() => onPlace(category.id))}
                />
              {/each}
            {/if}
          </MenuSub>
        {/if}
        {#if onMove}
          <MenuSub icon={FolderInput} text={t("PROJECT")} enabled={!busy}>
            {#snippet footer()}
              <MenuItem icon={Plus} text={t("ADD_PROJECT")} onclick={() => run(() => onMove(null))} />
            {/snippet}
            {#each projects as project (project.projectKey)}
              {const current = $derived(project.projectKey === currentProjectKey)}
              <MenuItem
                text={projectLabel(project)}
                selected={current}
                onclick={() => run(() => (current || !project.path ? undefined : onMove(project.path)))}
              />
            {/each}
          </MenuSub>
        {/if}
        <MenuItem icon={Copy} text={t("COPY_SESSION_ID")} onclick={() => run(() => void copyText(sessionId))} />
        {#if onDelete}
          <MenuItem icon={Trash2} danger text={t(trash ? "TRASH" : "DELETE")} onclick={() => run(onDelete)} />
        {/if}
      </RowMenu>
    </div>
  {/if}
</div>
