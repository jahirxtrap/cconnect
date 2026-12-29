<script lang="ts">
  import { openFilePreview, viewAction } from "$lib/app/filePreview";
  import type { OpenPlace } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { nameOf, type DrawingSource } from "$lib/markdown/drawing";
  import { contextServer, contextSharedFolder } from "$lib/services/serverContext";
  import { drawingActions } from "./drawingActions";
  import DrawingView from "./DrawingView.svelte";
  import FileActionsPopup from "./FileActionsPopup.svelte";
  import { MEDIA_FRAME_CLASS } from "./mediaFrame";
  import { menuPointOf, type MenuPoint } from "./menuSurface";
  import type { FileActionEntry } from "./sharedFileActions";

  interface Props {
    svg: string;
    size: string;
  }

  const { svg, size }: Props = $props();

  const server = contextServer();
  const folder = contextSharedFolder();

  let drawn = $state<SVGSVGElement | null>(null);
  let menu = $state<{ at: MenuPoint | null } | null>(null);

  const name = $derived((drawn && nameOf(drawn)) ?? t("DRAWING"));
  const source = $derived<DrawingSource>({ svg: () => svg, server: server(), folder: folder() });

  const open = (place: OpenPlace | null = null) =>
    openFilePreview({ url: "", name, kind: "drawing", drawing: source, onDelete: null }, place);

  const actions = $derived<FileActionEntry[]>([
    viewAction(open),
    ...drawingActions(() => drawn, name, source),
  ]);
</script>

<div class="flex w-full justify-center select-none">
  <div
    class="relative flex items-center justify-center overflow-hidden {MEDIA_FRAME_CLASS} bg-card"
    style:width="min(100%, {size})"
    style:aspect-ratio="1"
  >
    <button
      type="button"
      onclick={() => open()}
      oncontextmenu={(event) => {
        event.preventDefault();
        menu = { at: menuPointOf(event) };
      }}
      aria-label={name}
      class="flex size-full cursor-pointer items-center justify-center"
    >
      <DrawingView {svg} bind:drawn class="size-full *:size-full" />
    </button>
  </div>
</div>

{#if menu}
  <FileActionsPopup title={name} {actions} at={menu.at} onDismiss={() => (menu = null)} />
{/if}
