<script lang="ts">
  import ChevronLeft from "@lucide/svelte/icons/chevron-left";
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import type { PreviewRequest } from "$lib/app/navigation.svelte";
  import { isEditing } from "$lib/data/paneFocus.svelte";
  import { previewKindOf } from "$lib/data/previewKind";
  import { formatMediaTime } from "$lib/data/time";
  import { t } from "$lib/i18n/index.svelte";
  import { mediaDuration } from "$lib/services/mediaDuration";
  import FileThumb from "$lib/ui/FileThumb.svelte";
  import { MEDIA_SCRIM_CLASS, ON_MEDIA_CLASS } from "$lib/ui/mediaFrame";
  import { ROUND_ARROW_CLASS, ROUND_ICON_SIZE } from "$lib/ui/roundButton";
  import { nearView } from "$lib/ui/nearView";
  import { HSCROLL_CLASS, hscrollbar } from "$lib/ui/scrollbar";
  import { TILE_FRAME_CLASS, TILE_IDLE_CLASS, TILE_LINE_CLASS, TILE_SELECTED_CLASS } from "$lib/ui/tile";

  interface Props {
    items: PreviewRequest[];
    index: number;
    onStep: (step: number) => void;
    onPick: (index: number) => void;
  }

  const { items, index, onStep, onPick }: Props = $props();

  const STEP_KEYS: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1 };

  let strip = $state<HTMLDivElement | null>(null);
  let shown = $state<boolean[]>([]);

  $effect(() => {
    const child = strip?.children[index] as HTMLElement | undefined;
    child?.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });
  });

  const onkeydown = (event: KeyboardEvent) => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (isEditing() || event.target instanceof HTMLMediaElement || event.target instanceof HTMLSelectElement) return;
    const step = STEP_KEYS[event.key];
    if (!step) return;
    event.preventDefault();
    onStep(step);
  };
</script>

<svelte:window {onkeydown} />

<div class="flex shrink-0 items-center gap-2 p-(--page-inset)">
  <button type="button" class={ROUND_ARROW_CLASS} disabled={index <= 0} aria-label={t("PREVIOUS_FILE")} onclick={() => onStep(-1)}>
    <ChevronLeft size={ROUND_ICON_SIZE} />
  </button>
  <div
    bind:this={strip}
    {@attach hscrollbar({ wheel: true })}
    class="{HSCROLL_CLASS} flex min-w-0 flex-1 gap-1.5 rounded-lg"
  >
    {#each items as item, position (item.url)}
      {const active = $derived(position === index)}
      <button
        type="button"
        title={item.name}
        aria-current={active}
        {@attach nearView(() => (shown[position] = true))}
        onclick={() => onPick(position)}
        class="{TILE_FRAME_CLASS} size-14 shrink-0 cursor-pointer"
      >
        <FileThumb url={item.url} name={item.name} poster={item.poster} class="size-full" />
        {#if shown[position] && previewKindOf(item.name) === "video"}
          {#await mediaDuration(item.url) then seconds}
            {#if seconds !== null}
              <span
                class="pointer-events-none absolute bottom-1 left-1/2 max-w-[calc(100%-0.5rem)] -translate-x-1/2 truncate rounded-sm {MEDIA_SCRIM_CLASS} px-0.5 text-body-sm {ON_MEDIA_CLASS} tabular-nums"
                >{formatMediaTime(seconds)}</span
              >
            {/if}
          {/await}
        {/if}
        <span class="{TILE_LINE_CLASS} z-10 {active ? TILE_SELECTED_CLASS : TILE_IDLE_CLASS}"></span>
      </button>
    {/each}
  </div>
  <button
    type="button"
    class={ROUND_ARROW_CLASS}
    disabled={index >= items.length - 1}
    aria-label={t("NEXT_FILE")}
    onclick={() => onStep(1)}
  >
    <ChevronRight size={ROUND_ICON_SIZE} />
  </button>
</div>
