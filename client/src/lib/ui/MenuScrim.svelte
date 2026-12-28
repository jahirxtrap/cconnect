<script lang="ts" module>
  export const DISMISS_MENUS = "cconnect:dismiss-menus";

  let openCount = 0;

  export const dismissMenus = () => window.dispatchEvent(new Event(DISMISS_MENUS));

  export const menusOpen = () => openCount > 0;
</script>

<script lang="ts">
  import { Portal } from "bits-ui";
  import { pushDismiss } from "$lib/app/dismissStack";
  import { TOUCH_SLOP } from "./press";

  interface Props {
    open: boolean;
    onDismiss: () => void;
  }

  const { open, onDismiss }: Props = $props();

  const DRAG_REACH = 2 * TOUCH_SLOP;

  let holding = $state(false);
  let start: { x: number; y: number } | null = null;

  const dismiss = () => {
    if (open && start) onDismiss();
  };

  const press = (event: PointerEvent) => {
    event.preventDefault();
    event.stopPropagation();
    holding = true;
    start = { x: event.clientX, y: event.clientY };
    if (event.pointerType !== "touch") dismiss();
  };

  const release = () => requestAnimationFrame(() => (holding = false));

  const lift = (event: PointerEvent) => {
    if (start && Math.hypot(event.clientX - start.x, event.clientY - start.y) > DRAG_REACH) dismiss();
    release();
  };

  $effect(() => {
    if (!open) return;
    start = null;
    openCount += 1;
    const close = () => onDismiss();
    const release = pushDismiss(close, { covering: false });
    window.addEventListener(DISMISS_MENUS, close);
    return () => {
      openCount -= 1;
      release();
      window.removeEventListener(DISMISS_MENUS, close);
    };
  });
</script>

{#if open || holding}
  <Portal>
    <div
      role="presentation"
      data-menu-scrim
      class="pointer-events-auto fixed inset-0 z-65 touch-none overscroll-contain"
      onpointerdown={press}
      onpointerup={lift}
      onpointercancel={release}
      onclick={dismiss}
      oncontextmenu={(event) => {
        event.preventDefault();
        dismiss();
      }}
      onwheel={(event) => event.preventDefault()}
    ></div>
  </Portal>
{/if}
