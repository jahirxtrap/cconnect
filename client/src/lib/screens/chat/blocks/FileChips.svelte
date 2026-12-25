<script lang="ts">
  import type { SharedFile } from "$lib/data/chatModels";
  import Chip from "$lib/ui/Chip.svelte";
  import { fileIcon } from "$lib/ui/fileIcons";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";

  interface Props {
    files: SharedFile[];
    onSharedLink?: ((url: string, filename: string) => void) | null;
    onSharedMenu?: SharedMenuHandler | null;
  }

  const { files, onSharedLink = null, onSharedMenu = null }: Props = $props();
</script>

{#each files as file (file.url)}
  <Chip
    name={file.name}
    url={file.url}
    file
    icon={fileIcon(file.name)}
    onclick={() => onSharedLink?.(file.url, file.name)}
    onmenu={onSharedMenu ? (at) => onSharedMenu(file.url, file.name, at) : null}
  />
{/each}
