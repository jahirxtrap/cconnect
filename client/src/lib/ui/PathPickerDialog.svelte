<script lang="ts">
  import { untrack } from "svelte";
  import Folder from "@lucide/svelte/icons/folder";
  import FolderSearch from "@lucide/svelte/icons/folder-search";
  import HardDrive from "@lucide/svelte/icons/hard-drive";
  import Upload from "@lucide/svelte/icons/upload";
  import { acceptsFile } from "$lib/data/previewKind";
  import { t } from "$lib/i18n/index.svelte";
  import { isDesktop } from "$lib/platform";
  import { systemApi, type DirEntry, type DirListing } from "$lib/services/systemApi";
  import Button from "./Button.svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { middleEllipsis } from "./ellipsis";
  import EmptyState from "./EmptyState.svelte";
  import { fileIcon } from "./fileIcons";
  import CompactDialog from "./CompactDialog.svelte";
  import { LIST_ROW_CLASS, MENU_ICON_SIZE } from "./menuSurface";
  import PathBar from "./PathBar.svelte";
  import Pressable from "./Pressable.svelte";
  import TooltipIconButton from "./TooltipIconButton.svelte";
  import { pickPath } from "./pathPicker.svelte";

  interface Props {
    mode?: "dir" | "file";
    start?: string;
    accept?: string;
    onUpload?: ((file: File) => void) | null;
    onConfirm: (path: string) => void;
    onDismiss: () => void;
  }

  const { mode = "dir", start = "", accept = "", onUpload = null, onConfirm, onDismiss }: Props = $props();

  const WINDOWS_SEPARATOR = "\\";
  const SEPARATOR = "/";

  let uploadInput = $state<HTMLInputElement | null>(null);

  const local = async () => {
    const selected = await pickPath(mode);
    if (selected && selected !== "fallback") onConfirm(selected);
  };

  const uploaded = (event: Event) => {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    input.value = "";
    if (file) onUpload?.(file);
  };

  let listing = $state<DirListing | null>(null);
  let loading = $state(true);
  let picked = $state<string | null>(null);

  const open = async (path: string) => {
    loading = true;
    const next = await systemApi.dirs(path, mode === "file");
    if (next) listing = next;
    picked = null;
    loading = false;
  };

  void open(untrack(() => start));

  const target = $derived(mode === "file" ? picked : (listing?.path ?? null));
  const separator = $derived(listing?.path.includes(WINDOWS_SEPARATOR) ? WINDOWS_SEPARATOR : SEPARATOR);
  const root = $derived.by(() => {
    if (!listing) return SEPARATOR;
    const path = listing.path.toLowerCase();
    return listing.roots.find((item) => path.startsWith(item.toLowerCase())) ?? separator;
  });
  const rootLabel = $derived(root.replaceAll(separator, "") || null);

  const choosable = (entry: DirEntry) => (mode === "dir" ? entry.isDir : !entry.isDir && acceptsFile(entry.name, accept));

  const entries = $derived(listing ? listing.entries.filter((entry) => entry.isDir || choosable(entry)) : []);

  const press = (entry: DirEntry) => {
    if (entry.isDir) void open(entry.path);
    else picked = entry.path;
  };
</script>

<CompactDialog title={t("CHOOSE")} {onDismiss} fullHeight loading={loading && !listing}>
  {#snippet titleTrailing()}
    {#if onUpload}
      <TooltipIconButton label={t("DEVICE_APK_LOCAL")} onclick={() => uploadInput?.click()}>
        <Upload />
      </TooltipIconButton>
      <input bind:this={uploadInput} type="file" {accept} onchange={uploaded} class="hidden" />
    {:else if isDesktop}
      <TooltipIconButton label={t("BROWSE")} onclick={() => void local()}>
        <FolderSearch />
      </TooltipIconButton>
    {/if}
  {/snippet}
  {#snippet header()}
    {#if listing}
      <div class="[--page-inset:0px]">
        <PathBar
          path={listing.path}
          {root}
          {separator}
          rootIcon={HardDrive}
          label={rootLabel}
          onNavigate={(path) => void open(path)}
        />
      </div>
    {/if}
  {/snippet}
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => target && onConfirm(target)} enabled={!!target}>{t("CHOOSE")}</Button>
  {/snippet}
  <div class="flex min-h-full flex-col">
    {#if listing}
      {#if listing.roots.length > 1}
        {#each listing.roots as item (item)}
          <Pressable onclick={() => void open(item)} class={LIST_ROW_CLASS}>
            <HardDrive size={MENU_ICON_SIZE} class="shrink-0 text-on-surface-variant" />
            <span class="min-w-0 flex-1 truncate text-body-md">{item}</span>
          </Pressable>
        {/each}
      {/if}
      {#each entries as entry (entry.path)}
        {const Icon = $derived(entry.isDir ? Folder : fileIcon(entry.name))}
        <Pressable onclick={() => press(entry)} class="{LIST_ROW_CLASS} {picked === entry.path ? 'bg-accent/14' : ''}">
          <Icon size={MENU_ICON_SIZE} class="shrink-0 {choosable(entry) ? 'text-accent' : 'text-on-surface-variant'}" />
          <span {@attach middleEllipsis(entry.name)} class="min-w-0 flex-1 truncate text-body-md"></span>
        </Pressable>
      {/each}
    {:else}
      <EmptyState
        text={serverStatus.unavailable ? t("SERVER_UNAVAILABLE") : t("CONNECTION_ERROR")}
        class="flex-1"
      />
    {/if}
  </div>
</CompactDialog>
