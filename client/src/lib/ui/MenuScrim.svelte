<script lang="ts" module>
  export const DISMISS_MENUS = "cconnect:dismiss-menus";

  let openCount = 0;

  export const dismissMenus = () => window.dispatchEvent(new Event(DISMISS_MENUS));

  export const menusOpen = () => openCount > 0;
</script>

<script lang="ts">
  import { Portal } from "bits-ui";
  import { pushDismiss } from "$lib/app/dismissStack";

  interface Props {
    open: boolean;
    onDismiss: () => void;
  }

  const { open, onDismiss }: Props = $props();

  let holding = $state(false);

  const isFinger = (event: PointerEvent) => event.pointerType === "touch";

  const press = (event: PointerEvent) => {
    event.preventDefault();
    event.stopPropagation();
    holding = true;
    if (!isFinger(event)) onDismiss();
  };

  const release = () => requestAnimationFrame(() => (holding = false));

  const lift = (event: PointerEvent) => {
    if (isFinger(event)) onDismiss();
    release();
  };

  $effect(() => {
    if (!open) return;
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
    <!-- svelte-ignore a11y_no_static_element_interactions -->
    <div
      data-menu-scrim
      class="pointer-events-auto fixed inset-0 z-65 touch-none overscroll-contain"
      onpointerdown={press}
      onpointerup={lift}
      onpointercancel={release}
      onwheel={(event) => event.preventDefault()}
    ></div>
  </Portal>
{/if}
