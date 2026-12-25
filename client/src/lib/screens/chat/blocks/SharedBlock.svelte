<script lang="ts">
  import FolderSymlink from "@lucide/svelte/icons/folder-symlink";
  import type { SharedFile } from "$lib/data/chatModels";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { contextServer } from "$lib/services/serverContext";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import SaveFilesButtons from "$lib/ui/SaveFilesButtons.svelte";
  import Collapsible from "./Collapsible.svelte";
  import FileChips from "./FileChips.svelte";

  interface Props {
    files: SharedFile[];
    onSharedLink?: ((url: string, filename: string) => void) | null;
    onSharedMenu?: SharedMenuHandler | null;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
  }

  const {
    files,
    onSharedLink = null,
    onSharedMenu = null,
    expanded = null,
    onToggle = null,
  }: Props = $props();

  const server = contextServer();
  const listed = $derived(files.map((file) => ({ ...file, url: backend.resolveShared(file.url, server()) })));
</script>

<Collapsible
  label={t("SHARED_WITH_YOU")}
  stat={plural("FILE_COUNT", listed.length)}
  icon={FolderSymlink}
  tone="action"
  {expanded}
  {onToggle}
>
  <div class="flex flex-wrap items-center gap-1.5">
    <FileChips files={listed} {onSharedLink} {onSharedMenu} />
  </div>
  <div class="mt-2.5">
    <SaveFilesButtons files={listed} />
  </div>
</Collapsible>
