<script lang="ts">
  import ArrowDown from "@lucide/svelte/icons/arrow-down";
  import ArrowUp from "@lucide/svelte/icons/arrow-up";
  import Check from "@lucide/svelte/icons/check";
  import FolderOpen from "@lucide/svelte/icons/folder-open";
  import X from "@lucide/svelte/icons/x";
  import { openFilePreview, openLocalPreview } from "$lib/app/filePreview";
  import { transfers, type Transfer } from "$lib/data/transfers.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { isDesktop } from "$lib/platform";
  import { dragSaved, openSavedFile, revealSaved } from "$lib/services/sharedFiles";
  import { MENU_ICON_SIZE } from "./menuSurface";
  import ProgressRing from "./ProgressRing.svelte";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  const ROW_ACTION_CLASS = "pointer-events-auto size-7";

  const open = async ({ saved, url, name }: Transfer) => {
    if (saved instanceof Blob) return openLocalPreview(saved, name);
    if (saved) {
      if (!(await openSavedFile(saved))) transfers.gone = name;
      return;
    }
    if (url) openFilePreview({ url, name, onDelete: null });
  };
</script>

{#each transfers.items as item (item.id)}
  {@const openable = item.status === "done" && (item.saved !== null || item.url.length > 0)}
  {@const path = typeof item.saved === "string" ? item.saved : ""}
  {@const local = isDesktop && item.status === "done" && path.length > 0}
  <div
    role="listitem"
    data-press={openable ? "" : "off"}
    draggable={local}
    ondragstart={(event) => {
      if (!local) return;
      event.preventDefault();
      void dragSaved(path);
    }}
    class="relative flex items-center gap-2 rounded-item px-2.5 py-1.5"
  >
    {#if openable}
      <button
        type="button"
        onclick={() => void open(item)}
        aria-label={item.name}
        class="absolute inset-0 cursor-pointer rounded-item transition-colors hover:bg-hover"
      ></button>
    {/if}
    <span class="pointer-events-none relative flex min-w-0 flex-1 items-center gap-2">
      {#if item.kind === "upload"}
        <ArrowUp size={MENU_ICON_SIZE} class="shrink-0 text-on-surface-variant" />
      {:else}
        <ArrowDown size={MENU_ICON_SIZE} class="shrink-0 text-on-surface-variant" />
      {/if}
      <span class="min-w-0 flex-1 truncate text-body-md {item.status === 'done' ? 'text-on-surface-variant' : ''}">
        {item.name}
      </span>
    </span>
    <span class="pointer-events-none relative -my-1 -mr-1.5 flex shrink-0 items-center">
      <span class="flex size-7 items-center justify-center">
        {#if item.status === "active"}
          <ProgressRing value={item.progress} size={MENU_ICON_SIZE} stroke={2} />
        {:else if item.status === "done"}
          <Check size={MENU_ICON_SIZE} class="text-accent" />
        {:else}
          <X size={MENU_ICON_SIZE} class="text-red" />
        {/if}
      </span>
      {#if item.status === "active"}
        <TooltipIconButton
          label={t("CANCEL")}
          class={ROW_ACTION_CLASS}
          data-press="off"
          onclick={() => transfers.cancel(item.id)}
        >
          <X />
        </TooltipIconButton>
      {:else if local}
        <TooltipIconButton
          label={t("SHOW_IN_FOLDER")}
          class={ROW_ACTION_CLASS}
          data-press="off"
          onclick={async () => {
            if (!(await revealSaved(path))) transfers.gone = item.name;
          }}
        >
          <FolderOpen />
        </TooltipIconButton>
      {/if}
    </span>
  </div>
{/each}
