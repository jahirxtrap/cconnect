<script lang="ts">
  import type { GalleryFile, Generated } from "$lib/data/chatModels";
  import { fileNameOf } from "$lib/data/paths";
  import { t } from "$lib/i18n/index.svelte";
  import type { GalleryItem } from "$lib/markdown/cconnectBlock";
  import { contextServer } from "$lib/services/serverContext";
  import { downloadUrl, relativeFromUrl } from "$lib/services/sharedApi";
  import AudioCard from "$lib/ui/AudioCard.svelte";
  import CconnectBlockView from "$lib/ui/CconnectBlockView.svelte";
  import { holderUrl, menuPointOf, sharedHolderOf, type SharedMenuHandler } from "$lib/ui/menuSurface";
  import { WorkClock } from "../workClock.svelte";

  interface Props {
    generated: Generated;
    startedAt: number | null;
    onOpen: (url: string, filename: string, gallery?: GalleryFile[]) => void;
    onMenu?: SharedMenuHandler | null;
  }

  const { generated, startedAt, onOpen, onMenu = null }: Props = $props();

  const clock = new WorkClock(
    () => (generated.pending ? startedAt : null),
    () => true,
  );

  const server = contextServer();

  const waiting = $derived({ text: t("GENERATING"), elapsed: clock.workedFor(startedAt) });

  const items = $derived.by((): GalleryItem[] => {
    if (!generated.pending) return generated.files.map((path) => ({ url: downloadUrl(path, server()), alt: generated.prompt }));
    return Array.from({ length: generated.pending }, () => ({ url: "", waiting }));
  });

  const openMenu = (event: MouseEvent) => {
    const holder = sharedHolderOf(event.target);
    const url = holder && holderUrl(holder);
    const path = url && relativeFromUrl(url);
    if (!path || !onMenu) return;
    event.preventDefault();
    onMenu(url, fileNameOf(path), menuPointOf(event));
  };
</script>

<div role="presentation" oncontextmenu={openMenu} class="w-full px-(--page-inset)">
  {#if generated.kind === "audio" && generated.pending}
    <div class="flex w-full justify-center select-none">
      <AudioCard tracks={[{ url: "", name: "", title: generated.prompt }]} {waiting} {onOpen} />
    </div>
  {:else}
    <CconnectBlockView data={{ type: "gallery", items }} {onOpen} />
  {/if}
</div>
