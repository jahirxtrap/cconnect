<script lang="ts">
  import ArrowDown from "@lucide/svelte/icons/arrow-down";
  import ArrowUp from "@lucide/svelte/icons/arrow-up";
  import Check from "@lucide/svelte/icons/check";
  import X from "@lucide/svelte/icons/x";
  import { openFilePreview, openLocalPreview } from "$lib/app/filePreview";
  import { transfers, type Transfer } from "$lib/data/transfers.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { isDesktop } from "$lib/platform";
  import { dragSaved, openSavedFile } from "$lib/services/sharedFiles";
  import ProgressRing from "./ProgressRing.svelte";

  const open = async ({ saved, url, name }: Transfer) => {
    if (saved instanceof Blob) return openLocalPreview(saved, name);
    if (saved && (await openSavedFile(saved))) return;
    if (url) openFilePreview({ url, name, onDelete: null });
  };
</script>

{#each transfers.items as item (item.id)}
  {@const openable = item.status === "done" && (item.saved !== null || item.url.length > 0)}
  {@const path = typeof item.saved === "string" ? item.saved : ""}
  {@const dragging = isDesktop && item.status === "done" && path.length > 0}
  <div
    role="listitem"
    data-press={openable ? "" : "off"}
    draggable={dragging}
    ondragstart={(event) => {
      if (!dragging) return;
      event.preventDefault();
      void dragSaved(path);
    }}
    class="flex items-center gap-2.5 rounded-item px-2.5 py-1.5 transition-colors {openable ? 'hover:bg-hover' : ''}"
  >
    {#if item.kind === "upload"}
      <ArrowUp size={16} class="shrink-0 text-on-surface-variant" />
    {:else}
      <ArrowDown size={16} class="shrink-0 text-on-surface-variant" />
    {/if}
    <button
      type="button"
      disabled={!openable}
      onclick={() => void open(item)}
      class="block min-w-0 flex-1 truncate text-left text-body-md {item.status === 'done'
        ? 'text-on-surface-variant'
        : ''} {openable ? 'cursor-pointer' : 'cursor-default'}"
    >
      {item.name}
    </button>
    {#if item.status === "active"}
      <ProgressRing value={item.progress} size={16} stroke={2} />
      <button
        type="button"
        data-press="off"
        onclick={() => transfers.cancel(item.id)}
        aria-label={t("CANCEL")}
        class="cursor-pointer text-on-surface-variant transition-colors hover:text-on-surface"
      >
        <X size={18} />
      </button>
    {:else if item.status === "done"}
      <Check size={18} class="text-accent" />
    {:else}
      <X size={18} class="text-red" />
    {/if}
  </div>
{/each}
