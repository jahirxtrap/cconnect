<script lang="ts">
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical";
  import { datedName } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import { isTouch } from "$lib/platform";
  import { canCopyImage, copyImage } from "$lib/platform/clipboard";
  import Button from "$lib/ui/Button.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import CompactDialog, { DIALOG_PAGE_CLASS } from "$lib/ui/CompactDialog.svelte";
  import FileActionItems from "$lib/ui/FileActionItems.svelte";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import { viewportScrollbar } from "$lib/ui/scrollbar";
  import SelectChip from "$lib/ui/SelectChip.svelte";
  import SharedLinkActionsDialog from "$lib/ui/SharedLinkActionsDialog.svelte";
  import { FILE_ACTION_LOOK, FILE_ACTIONS, type FileAction, type FileActionEntry } from "$lib/ui/sharedFileActions";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { capture } from "./capture.svelte";

  let menu = $state(false);
  let sheet = $state(false);

  const filename = $derived(capture.current ? datedName(capture.current.title, "png") : "");
  const ready = $derived(capture.image !== null);

  const deliver = (action: FileAction) => async () => {
    const image = capture.blob();
    const name = filename;
    capture.close();
    await action.run({ blob: await image }, name);
  };

  const actions: FileActionEntry[] = FILE_ACTIONS.map((action) => ({ id: action.id, run: deliver(action) }));
  const save = actions.find((action) => action.id === "save");

  const copy = async () => {
    await copyImage(capture.blob());
    capture.close();
  };

  const show = (image: HTMLCanvasElement) => (node: HTMLElement) => {
    node.replaceChildren(image);
  };
</script>

{#if capture.current}
  {const request = $derived(capture.current)}
  <CompactDialog title={t("CAPTURE")} onDismiss={() => capture.close()} paged>
    {#snippet titleTrailing()}
      {#if isTouch}
        <TooltipIconButton label={t("MORE_OPTIONS")} enabled={ready} onclick={() => (sheet = true)}>
          <EllipsisVertical />
        </TooltipIconButton>
      {:else}
        <PopupMenu open={menu} onOpenChange={(value) => (menu = value)} label={t("MORE_OPTIONS")}>
          {#snippet triggerChild(props)}
            <TooltipIconButton label={t("MORE_OPTIONS")} enabled={ready} {...props}>
              <EllipsisVertical />
            </TooltipIconButton>
          {/snippet}
          <FileActionItems {actions} />
        </PopupMenu>
      {/if}
    {/snippet}
    <div {@attach viewportScrollbar} class="{DIALOG_PAGE_CLASS} min-h-0 shrink">
      {#if capture.image}
        <div {@attach show(capture.image)} class="flex justify-center [&>canvas]:h-auto [&>canvas]:max-w-full [&>canvas]:rounded-panel"></div>
      {:else}
        <div class="flex min-h-40 items-center justify-center">
          {#if capture.failed}
            <p class="p-4 text-body-md text-on-surface-variant">{t("CAPTURE_FAILED")}</p>
          {:else}
            <CenteredProgress />
          {/if}
        </div>
      {/if}
    </div>
    <div class="flex shrink-0 flex-wrap gap-1.5 px-5 pt-3">
      <SelectChip
        label={t("CAPTURE_FRAME")}
        selected={capture.look.frame}
        onclick={() => capture.setLook({ frame: !capture.look.frame })}
      />
      {#if request.art}
        <SelectChip
          label={t("CAPTURE_BACKDROP")}
          selected={capture.look.background}
          onclick={() => capture.setLook({ background: !capture.look.background })}
        />
      {/if}
      {#if request.code}
        <SelectChip
          label={t("LINE_NUMBERS")}
          selected={capture.look.lineNumbers}
          onclick={() => capture.setLook({ lineNumbers: !capture.look.lineNumbers })}
        />
      {/if}
    </div>
    {#snippet buttons()}
      <Button onclick={() => capture.close()} variant="outlined">{t("CANCEL")}</Button>
      {#if canCopyImage}
        <Button onclick={() => void copy()} enabled={ready}>{t("COPY")}</Button>
      {:else if save}
        <Button onclick={() => void save.run()} enabled={ready}>{t(FILE_ACTION_LOOK.save.label)}</Button>
      {/if}
    {/snippet}
  </CompactDialog>
{/if}

{#if sheet}
  <SharedLinkActionsDialog {filename} {actions} onDismiss={() => (sheet = false)} />
{/if}
