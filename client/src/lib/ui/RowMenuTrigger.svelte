<script lang="ts">
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical";
  import { untrack } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { holdFocus } from "./keepFocus";
  import { ROW_MENU_TRIGGER_CLASS, rowMenuReveal } from "./RowMenu.svelte";

  interface Props {
    open: boolean;
    onOpen: (anchor: HTMLElement) => void;
    onClose: () => void;
    shown?: boolean;
  }

  const { open, onOpen, onClose, shown = false }: Props = $props();

  $effect(() => () => {
    if (untrack(() => open)) onClose();
  });
</script>

<div class="flex {rowMenuReveal(shown || open)}">
  <button
    type="button"
    aria-label={t("MORE_OPTIONS")}
    aria-haspopup="menu"
    aria-expanded={open}
    data-state={open ? "open" : "closed"}
    class={ROW_MENU_TRIGGER_CLASS}
    onmousedown={holdFocus}
    onclick={(event) => (open ? onClose() : onOpen(event.currentTarget))}
  >
    <EllipsisVertical size={16} />
  </button>
</div>
