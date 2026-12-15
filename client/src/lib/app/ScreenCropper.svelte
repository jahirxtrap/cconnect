<script lang="ts">
  import { pushDismiss } from "$lib/app/dismissStack";
  import { t } from "$lib/i18n/index.svelte";
  import { isTouch } from "$lib/platform";
  import type { CropArea } from "$lib/platform/screenCapture.svelte";
  import { MOUSE_SLOP } from "$lib/ui/press";
  import { OWN_SWIPE } from "$lib/ui/swipe";

  interface Props {
    source: string;
    onPick: (area: CropArea | null) => void;
    class?: string;
  }

  const { source, onPick, class: className = "" }: Props = $props();

  let stage = $state<HTMLElement | null>(null);
  let origin = $state<{ x: number; y: number } | null>(null);
  let area = $state<CropArea | null>(null);
  let size = $state({ width: 0, height: 0 });

  const pointOf = (event: PointerEvent) => {
    const box = stage!.getBoundingClientRect();
    return {
      x: Math.min(Math.max(event.clientX - box.left, 0), box.width),
      y: Math.min(Math.max(event.clientY - box.top, 0), box.height),
    };
  };

  const press = (event: PointerEvent) => {
    if (event.button !== 0) return;
    (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
    origin = pointOf(event);
    area = null;
  };

  const move = (event: PointerEvent) => {
    if (!origin) return;
    const point = pointOf(event);
    area = {
      x: Math.min(origin.x, point.x),
      y: Math.min(origin.y, point.y),
      width: Math.abs(point.x - origin.x),
      height: Math.abs(point.y - origin.y),
    };
  };

  const release = () => {
    origin = null;
    if (!area || area.width <= MOUSE_SLOP || area.height <= MOUSE_SLOP) {
      area = null;
      return;
    }
    const { width, height } = size;
    onPick({ x: area.x / width, y: area.y / height, width: area.width / width, height: area.height / height });
  };

  const cancel = (event: Event) => {
    event.preventDefault();
    onPick(null);
  };

  const contextmenu = (event: Event) => {
    if (isTouch) event.preventDefault();
    else cancel(event);
  };

  const keydown = (event: KeyboardEvent) => {
    if (event.key === "Escape") cancel(event);
  };

  $effect(() => (isTouch ? pushDismiss(() => onPick(null)) : undefined));
</script>

<svelte:window onkeydown={keydown} />

<div {...OWN_SWIPE} class="fixed inset-0 flex items-center justify-center overflow-hidden bg-black select-none {className}">
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div
    bind:this={stage}
    bind:clientWidth={size.width}
    bind:clientHeight={size.height}
    onpointerdown={press}
    onpointermove={move}
    onpointerup={release}
    onpointercancel={release}
    oncontextmenu={contextmenu}
    class="relative cursor-crosshair touch-none"
  >
    <img src={source} alt="" draggable="false" class="block max-h-screen max-w-screen" />
    <div class="absolute inset-0 bg-black/55"></div>
    {#if area}
      <div
        style="left: {area.x}px; top: {area.y}px; width: {area.width}px; height: {area.height}px; background-image: url({source}); background-size: {size.width}px {size.height}px; background-position: -{area.x}px -{area.y}px"
        class="absolute outline-2 outline-accent"
      ></div>
    {/if}
  </div>
  {#if !area && !origin}
    <div class="pointer-events-none absolute top-[calc(var(--safe-top)+1.5rem)] left-1/2 w-max max-w-full -translate-x-1/2 rounded-full bg-float px-4 py-2 text-center text-body-md text-on-surface shadow-float">
      {t(isTouch ? "SCREEN_CROP_HINT_TOUCH" : "SCREEN_CROP_HINT")}
    </div>
  {/if}
</div>
