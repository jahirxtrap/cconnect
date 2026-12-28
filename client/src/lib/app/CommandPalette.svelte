<script lang="ts">
  import { Dialog } from "bits-ui";
  import { collectCommands, filterCommands, type CommandGroup } from "$lib/app/commands.svelte";
  import { pushDismiss } from "$lib/app/dismissStack";
  import { holdTitleBarCover, keepOnTitleBar } from "$lib/app/titleBarCover.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import { DIALOG_OVERLAY_CLASS, DIALOG_SURFACE_CLASS, MENU_ICON_SIZE, MENU_ITEM_CLASS } from "$lib/ui/menuSurface";
  import Pressable from "$lib/ui/Pressable.svelte";
  import { LIST_VIEWPORT_CLASS, viewportScrollbar } from "$lib/ui/scrollbar";
  import SearchBar from "$lib/ui/SearchBar.svelte";
  import SectionHeader from "$lib/ui/SectionHeader.svelte";

  interface Props {
    onDismiss: () => void;
  }

  const { onDismiss }: Props = $props();

  const GROUP_LABELS: Record<CommandGroup, string> = {
    action: "COMMANDS_ACTIONS",
    screen: "COMMANDS_SCREENS",
    chat: "CHATS",
    project: "PROJECTS",
    settings: "SETTINGS",
  };

  const commands = collectCommands();

  let query = $state("");
  let active = $state(0);
  let list = $state<HTMLDivElement | null>(null);

  const matches = $derived(filterCommands(commands, query));

  const groups = $derived(
    [...new Set(matches.map((command) => command.group))].map((group) => ({
      group,
      items: matches.filter((command) => command.group === group),
    })),
  );

  const shown = $derived(groups.flatMap((section) => section.items));

  const launch = (index: number) => {
    const command = shown[index];
    if (!command) return;
    command.run();
    onDismiss();
  };

  const move = (delta: number) => {
    if (!shown.length) return;
    active = (active + delta + shown.length) % shown.length;
  };

  const onKeydown = (event: KeyboardEvent) => {
    if (event.key === "ArrowDown") move(1);
    else if (event.key === "ArrowUp") move(-1);
    else if (event.key === "Enter") void launch(active);
    else return;
    event.preventDefault();
  };

  $effect(() => {
    void query;
    active = 0;
  });

  $effect(() => {
    void active;
    list?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  });

  $effect(() => pushDismiss(() => onDismiss()));
  $effect(holdTitleBarCover);
</script>

<Dialog.Root open onOpenChange={(value) => !value && onDismiss()}>
  <Dialog.Portal>
    <Dialog.Overlay class={DIALOG_OVERLAY_CLASS} />
    <Dialog.Content
      preventBodyPointerEvents={false}
      onInteractOutside={keepOnTitleBar}
      class="{DIALOG_SURFACE_CLASS} fixed inset-x-0 top-24 z-60 mx-auto flex max-h-[min(30rem,70%)] w-[min(40rem,calc(100vw-3rem))] flex-col overflow-hidden"
    >
      <Dialog.Title class="sr-only">{t("COMMANDS")}</Dialog.Title>
      <div class="shrink-0 p-2">
        <SearchBar
          value={query}
          oninput={(value) => (query = value)}
          placeholder={t("COMMANDS_SEARCH")}
          autofocus
          onkeydown={onKeydown}
        />
      </div>
      <div
        bind:this={list}
        {@attach viewportScrollbar}
        role="listbox"
        aria-label={t("COMMANDS")}
        class="scrollbar-thin min-h-0 flex-1 overflow-y-auto pb-2 {LIST_VIEWPORT_CLASS}"
      >
        {#each groups as section, index (section.group)}
          <SectionHeader label={t(GROUP_LABELS[section.group])} divider={index > 0} menu />
          {#each section.items as command (command.id)}
            {const index = $derived(shown.indexOf(command))}
            <div role="option" tabindex="-1" aria-selected={index === active} onpointermove={() => (active = index)}>
              <Pressable
                onclick={() => void launch(index)}
                hover={false}
                class="{MENU_ITEM_CLASS} text-body-md {index === active ? 'bg-hover' : ''}"
              >
                {#if command.icon}
                  <command.icon size={MENU_ICON_SIZE} class="shrink-0 text-on-surface-variant" />
                {/if}
                <span class="min-w-0 flex-1 truncate text-left">{command.label}</span>
                {#if command.detail}
                  <span class="min-w-0 shrink truncate text-body-sm text-on-surface-variant">
                    {command.detail}
                  </span>
                {/if}
                {#if command.hint}
                  <span class="shrink-0 text-caption text-faint">{command.hint}</span>
                {/if}
              </Pressable>
            </div>
          {/each}
        {:else}
          <EmptyState text={t("NO_RESULTS")} class="py-8" />
        {/each}
      </div>
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>
