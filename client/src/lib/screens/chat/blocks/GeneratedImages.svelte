<script lang="ts">
  import type { Drawing, GalleryFile } from "$lib/data/chatModels";
  import { fileNameOf } from "$lib/data/paths";
  import { t } from "$lib/i18n/index.svelte";
  import type { GalleryItem } from "$lib/markdown/cconnectBlock";
  import { contextServer } from "$lib/services/serverContext";
  import { downloadUrl, relativeFromUrl } from "$lib/services/sharedApi";
  import CconnectBlockView from "$lib/ui/CconnectBlockView.svelte";
  import { holderUrl, menuPointOf, sharedHolderOf, type SharedMenuHandler } from "$lib/ui/menuSurface";
  import { WorkClock } from "../workClock.svelte";

  interface Props {
    drawing: Drawing;
    startedAt: number | null;
    onOpen: (url: string, filename: string, gallery?: GalleryFile[]) => void;
    onMenu?: SharedMenuHandler | null;
  }

  const { drawing, startedAt, onOpen, onMenu = null }: Props = $props();

  const clock = new WorkClock(
    () => (drawing.pending ? startedAt : null),
    () => true,
  );

  const server = contextServer();

  const items = $derived.by((): GalleryItem[] => {
    if (!drawing.pending) return drawing.files.map((path) => ({ url: downloadUrl(path, server()), alt: drawing.prompt }));
    const waiting = { text: t("IMAGE_GENERATING"), elapsed: clock.workedFor(startedAt) };
    return Array.from({ length: drawing.pending }, () => ({ url: "", waiting }));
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
  <CconnectBlockView data={{ type: "gallery", items }} {onOpen} />
</div>
