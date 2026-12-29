<script lang="ts">
  import Copy from "@lucide/svelte/icons/copy";
  import FilePen from "@lucide/svelte/icons/file-pen";
  import type { DiffLine, NotebookCell } from "$lib/data/chatModels";
  import { countsOf, partOfEdit } from "$lib/data/diffLines";
  import { t } from "$lib/i18n/index.svelte";
  import { copyText } from "$lib/platform/clipboard";
  import ContextMenu from "$lib/ui/ContextMenu.svelte";
  import DiffCounts from "$lib/ui/DiffCounts.svelte";
  import DiffView from "$lib/ui/DiffView.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import { menuPointOf } from "$lib/ui/menuSurface";
  import { holdPress, swallowClick } from "$lib/ui/pointerGestures";
  import { TEXT_ACTION_ICONS } from "$lib/ui/textActions";
  import type { Running } from "../activityLook";
  import Collapsible from "./Collapsible.svelte";
  import type { HeadStatus } from "./headTones";
  import { editReplies, showsEdit } from "./shownEdits";

  interface Props {
    path: string;
    tool?: string | null;
    callId?: string | null;
    diffLines: DiffLine[];
    cell?: NotebookCell | null;
    labelOnly: boolean;
    status?: HeadStatus | null;
    running: Running;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
  }

  const {
    path,
    tool = null,
    callId = null,
    diffLines,
    cell = null,
    labelOnly,
    status = null,
    running,
    expanded = null,
    onToggle = null,
  }: Props = $props();

  const CELL_TEXTS: Record<string, string> = {
    replace: "NOTEBOOK_CELL_REPLACED",
    insert: "NOTEBOOK_CELL_INSERTED",
    delete: "NOTEBOOK_CELL_DELETED",
  };

  const reply = editReplies();

  let menu = $state<ContextMenu | null>(null);

  const applied = $derived(!running && !status);
  const edit = $derived(reply() && callId && !running && diffLines.length ? { id: callId, path, diffLines } : null);

  const headOf = (event: Event) => (event.target as Element).closest<HTMLElement>("[data-block-head]");

  const openMenu = (event: MouseEvent) => {
    const head = headOf(event);
    if (!edit || event.defaultPrevented || (!head && !document.getSelection()?.isCollapsed)) return;
    const at = menuPointOf(event);
    if (!at && !head) return;
    event.preventDefault();
    if (at) menu?.show(at, null);
  };

  const holdHead = (event: PointerEvent) => {
    const head = edit && event.pointerType === "touch" ? headOf(event) : null;
    if (!head) return;
    holdPress(event, () => {
      swallowClick();
      menu?.show(head, null);
    });
  };

  const cellText = $derived.by(() => {
    if (!cell) return null;
    if (cell.editMode === "insert" && !cell.cellId) return t("NOTEBOOK_CELL_INSERTED_FIRST");
    const key = CELL_TEXTS[cell.editMode];
    return key && cell.cellId ? t(key, cell.cellId) : null;
  });
</script>

<div {@attach showsEdit(edit)} role="presentation" oncontextmenu={openMenu} onpointerdown={holdHead} class="contents">
  <Collapsible
    label={tool ?? path}
    preview={tool ? path : null}
    previewTail
    previewOpen
    icon={FilePen}
    labelOnly={labelOnly || (!diffLines.length && !cellText)}
    {status}
    {running}
    {expanded}
    {onToggle}
  >
    {#snippet meta()}
      {#if applied}
        <DiffCounts {...countsOf(diffLines)} />
      {/if}
    {/snippet}
    <div class="chat-gap flex flex-col">
      {#if cellText}
        <p class="text-body-sm text-on-surface-variant">{cellText}</p>
      {/if}
      {#if diffLines.length}
        <DiffView {diffLines} />
      {/if}
    </div>
  </Collapsible>
</div>

{#if edit}
  <ContextMenu bind:this={menu}>
    <MenuItem icon={TEXT_ACTION_ICONS.reply} text={t("REPLY")} onclick={() => reply()?.(edit.id, partOfEdit(path, diffLines))} />
    <MenuItem icon={Copy} text={t("COPY_PATH")} onclick={() => void copyText(path)} />
  </ContextMenu>
{/if}
