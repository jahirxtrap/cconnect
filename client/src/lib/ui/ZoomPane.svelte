<script lang="ts">
  import type { Snippet } from "svelte";
  import { TOUCH_SLOP } from "./press";
  import { heldIn, type Span } from "./touchZoom";
  import { wheelZoomFactor } from "./wheelZoom";

  interface Props {
    minScale?: number;
    maxScale?: number;
    active?: boolean;
    doubleTap?: boolean;
    class?: string;
    children: Snippet;
  }

  const {
    minScale = 1,
    maxScale = 6,
    active = true,
    doubleTap = true,
    class: className = "",
    children,
  }: Props = $props();

  const DOUBLE_TAP_SCALE = 2.5;
  const HALF = 2;

  let scale = $state(1);
  let offsetX = $state(0);
  let offsetY = $state(0);

  let host = $state<HTMLDivElement | null>(null);
  const points = new Map<number, { x: number; y: number }>();
  let pinchDistance = 0;
  let pinchScale = 1;
  let dragX = 0;
  let dragY = 0;
  let originX = 0;
  let originY = 0;
  let dragging = false;

  const clamp = (value: number) => Math.min(maxScale, Math.max(minScale, value));

  export const reset = () => {
    scale = minScale;
    offsetX = 0;
    offsetY = 0;
  };

  $effect(() => {
    if (!active) reset();
  });

  $effect(() => {
    const node = host;
    if (!node) return;
    const own = (event: TouchEvent) => {
      if (scale > minScale || points.size >= 2) event.preventDefault();
    };
    node.addEventListener("touchmove", own, { passive: false });
    return () => node.removeEventListener("touchmove", own);
  });

  const spread = () => {
    const [first, second] = [...points.values()];
    return first && second ? Math.hypot(first.x - second.x, first.y - second.y) : 0;
  };

  const middle = () => {
    const [first, second] = [...points.values()];
    return { x: (first.x + second.x) / HALF, y: (first.y + second.y) / HALF };
  };

  const regrip = () => {
    if (points.size >= 2) {
      pinchDistance = spread();
      pinchScale = scale;
      return;
    }
    pinchDistance = 0;
    const [last] = [...points.values()];
    if (!last) return;
    dragX = last.x;
    dragY = last.y;
  };

  const moveTo = (x: number, y: number) => {
    if (!host) return;
    const [across, down] = [host.clientWidth, host.clientHeight].map((size): Span => [-size / HALF, size / HALF]);
    offsetX = heldIn(x, 0, scale, across, across);
    offsetY = heldIn(y, 0, scale, down, down);
  };

  const zoomAt = (target: number, clientX: number, clientY: number) => {
    const box = host?.getBoundingClientRect();
    if (!box) return;
    const next = clamp(target);
    const grown = next / scale;
    const pointX = clientX - box.left - box.width / HALF;
    const pointY = clientY - box.top - box.height / HALF;
    scale = next;
    if (scale <= minScale) reset();
    else moveTo(pointX - (pointX - offsetX) * grown, pointY - (pointY - offsetY) * grown);
  };

  const onPointerDown = (event: PointerEvent) => {
    if (!active) return;
    if (event.isPrimary) points.clear();
    points.set(event.pointerId, { x: event.clientX, y: event.clientY });
    dragX = originX = event.clientX;
    dragY = originY = event.clientY;
    dragging = false;
    if (points.size >= 2) regrip();
  };

  const onPointerMove = (event: PointerEvent) => {
    if (!points.has(event.pointerId)) return;
    points.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (points.size >= 2) {
      if (pinchDistance <= 0) return;
      event.preventDefault();
      const center = middle();
      zoomAt((pinchScale * spread()) / pinchDistance, center.x, center.y);
      return;
    }
    if (scale <= minScale) return;
    if (!dragging) {
      if (Math.hypot(event.clientX - originX, event.clientY - originY) <= TOUCH_SLOP) return;
      dragging = true;
      (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
    }
    event.preventDefault();
    moveTo(offsetX + event.clientX - dragX, offsetY + event.clientY - dragY);
    dragX = event.clientX;
    dragY = event.clientY;
  };

  const release = (event: PointerEvent) => {
    points.delete(event.pointerId);
    regrip();
  };

  const onWheel = (event: WheelEvent) => {
    if (!active) return;
    event.preventDefault();
    if (event.ctrlKey) zoomAt(scale * wheelZoomFactor(event), event.clientX, event.clientY);
    else moveTo(offsetX - event.deltaX, offsetY - event.deltaY);
  };

  const onDoubleClick = (event: MouseEvent) => {
    if (!active || !doubleTap) return;
    if (scale > minScale) reset();
    else zoomAt(DOUBLE_TAP_SCALE, event.clientX, event.clientY);
  };
</script>

<div
  role="presentation"
  bind:this={host}
  class="relative overflow-hidden {!active ? '' : scale > minScale ? 'touch-none' : 'touch-pan-x touch-pan-y'} {className}"
  onpointerdown={onPointerDown}
  onpointermove={onPointerMove}
  onpointerup={release}
  onpointercancel={release}
  onwheel={onWheel}
  ondblclick={onDoubleClick}
>
  <div
    class="h-full w-full cursor-pointer"
    style="transform: translate({offsetX}px, {offsetY}px) scale({scale}); transform-origin: center center"
  >
    {@render children()}
  </div>
</div>
