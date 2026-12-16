<script lang="ts">
  import { getCurrentWindow } from "@tauri-apps/api/window";
  import { t } from "$lib/i18n/index.svelte";
  import { BUBBLE_SIZE, companion } from "$lib/platform/companion.svelte";
  import AppLogo from "$lib/ui/AppLogo.svelte";
  import { MOUSE_SLOP } from "$lib/ui/press";

  let origin: { x: number; y: number } | null = null;
  let dragged = false;

  const press = (event: MouseEvent) => {
    if (event.button !== 0) return;
    origin = { x: event.screenX, y: event.screenY };
    dragged = false;
  };

  const move = (event: PointerEvent) => {
    if (!origin || Math.hypot(event.screenX - origin.x, event.screenY - origin.y) < MOUSE_SLOP) return;
    origin = null;
    dragged = true;
    companion.hideNotice();
    void getCurrentWindow().startDragging();
  };

  const open = () => {
    origin = null;
    if (!dragged) void companion.expand();
  };
</script>

<svelte:window onpointermove={move} />

<button
  type="button"
  aria-label={t("WINDOW_RESTORE")}
  title={t("WINDOW_RESTORE")}
  onpointerdown={press}
  onmousedown={press}
  onclick={open}
  style="width: {BUBBLE_SIZE}px; height: {BUBBLE_SIZE}px"
  class="companion-bubble fixed top-0 right-0 z-100 cursor-pointer rounded-full"
>
  <AppLogo size={BUBBLE_SIZE} companion round />
  {#if companion.unread}
    <span class="absolute top-0 right-0 size-3.5 rounded-full bg-red"></span>
  {/if}
</button>
