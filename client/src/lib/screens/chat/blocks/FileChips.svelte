<script lang="ts">
  import Chip from "$lib/ui/Chip.svelte";
  import { fileIcon } from "$lib/ui/fileIcons";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";

  interface Props {
    files: { name: string; url: string | null }[];
    onSharedLink?: ((url: string, filename: string) => void) | null;
    onSharedMenu?: SharedMenuHandler | null;
  }

  const { files, onSharedLink = null, onSharedMenu = null }: Props = $props();
</script>

{#each files as { name, url }, index (index)}
  <Chip
    {name}
    url={url ?? undefined}
    file
    icon={fileIcon(name)}
    onclick={url ? () => onSharedLink?.(url, name) : undefined}
    onmenu={url && onSharedMenu ? (at) => onSharedMenu(url, name, at) : null}
  />
{/each}
