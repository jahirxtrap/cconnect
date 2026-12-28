<script lang="ts">
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import FolderClosed from "@lucide/svelte/icons/folder-closed";
  import Plus from "@lucide/svelte/icons/plus";
  import { projectLabel, type ProjectInfo } from "$lib/data/models";
  import { t } from "$lib/i18n/index.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import ProjectPathDialog from "./ProjectPathDialog.svelte";
  import type { ChatState } from "./state.svelte";
  import { tabs } from "./tabs.svelte";

  interface Props {
    projects: ProjectInfo[];
    selected: string | null;
    onSelect: (projectKey: string | null) => void;
    owner?: ChatState;
    allowAll?: boolean;
    loading?: boolean;
    shown?: string;
    following?: boolean;
    onFollow?: (() => void) | null;
    class?: string;
  }

  const {
    projects,
    selected,
    onSelect,
    owner,
    allowAll = true,
    loading = false,
    shown,
    following = false,
    onFollow = null,
    class: className = "",
  }: Props = $props();

  const ICON_SIZE = 16;
  const ROW_CLASS = "flex h-8 w-full items-center gap-2 rounded-md px-2.5 text-on-surface-variant";

  let open = $state(false);
  let adding = $state(false);

  const nameOf = (projectKey: string | null) => {
    if (!projectKey) return t("ALL_PROJECTS");
    if (loading) return t("LOADING");
    const project = projects.find((item) => item.projectKey === projectKey);
    return project ? projectLabel(project) : projectKey;
  };

  const label = $derived(shown ?? nameOf(selected));
</script>

{#snippet content()}
  <FolderClosed size={ICON_SIZE} class="shrink-0" />
  <span class="min-w-0 flex-1 truncate text-left text-item-title text-on-surface">{label}</span>
{/snippet}

{#if (owner ?? tabs.state).lockedProject}
  <div class="{ROW_CLASS} {className}">{@render content()}</div>
{:else}
<PopupMenu
  {open}
  matchTriggerWidth
  triggerClass="{ROW_CLASS} cursor-pointer transition-colors hover:bg-hover {className}"
  onOpenChange={(value) => (open = value)}
>
  {#snippet trigger()}
    {@render content()}
    <ChevronDown size={ICON_SIZE} class="shrink-0" />
  {/snippet}
  {#if onFollow}
    <MenuItem
      text={t("FOLLOW_CHAT")}
      selected={following}
      onclick={() => {
        onFollow();
        open = false;
      }}
    />
  {/if}
  {#if allowAll}
    <MenuItem
      text={t("ALL_PROJECTS")}
      selected={!following && selected === null}
      onclick={() => {
        onSelect(null);
        open = false;
      }}
    />
  {/if}
  {#each projects as project (project.projectKey)}
    <MenuItem
      text={projectLabel(project)}
      selected={!following && selected === project.projectKey}
      onclick={() => {
        onSelect(project.projectKey);
        open = false;
      }}
    />
  {/each}
  {#snippet footer()}
    <MenuItem
      icon={Plus}
      text={t("ADD_PROJECT")}
      onclick={() => {
        adding = true;
        open = false;
      }}
    />
  {/snippet}
</PopupMenu>
{/if}

{#if adding}
  <ProjectPathDialog
    onConfirm={(path, name) => {
      adding = false;
      void (owner ?? tabs.state).addProject(path, name || null).then((key) => {
        if (key) onSelect(key);
      });
    }}
    onDismiss={() => (adding = false)}
  />
{/if}
