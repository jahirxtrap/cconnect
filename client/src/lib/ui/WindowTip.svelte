<script lang="ts">
  import { BitsConfig, Tooltip } from "bits-ui";
  import { fullscreen } from "$lib/platform/fullscreen.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { TOOLTIP_CLASS } from "./menuSurface";
  import TouchTip from "./TouchTip.svelte";
  import { visibleBox } from "./visibleBox";
  import type { WindowTips } from "./windowTips.svelte";

  const { tips }: { tips: WindowTips } = $props();

  const pointer = $derived(tips.pointer);
  const press = $derived(tips.press);
  const pressed = $derived(press?.node);

  const follow = (node: HTMLElement, gone: () => void) => {
    const check = () => {
      if (!node.isConnected || node.getClientRects().length === 0 || node.matches(":disabled")) gone();
    };
    const scrolled = (event: Event) => {
      if (event.target instanceof Node && event.target.contains(node)) gone();
    };
    const sizes = new ResizeObserver(check);
    const attributes = new MutationObserver(check);
    sizes.observe(node);
    attributes.observe(node, { attributes: true, attributeFilter: ["disabled"] });
    window.addEventListener("scroll", scrolled, { capture: true, passive: true });
    return () => {
      sizes.disconnect();
      attributes.disconnect();
      window.removeEventListener("scroll", scrolled, { capture: true });
    };
  };

  $effect(() => {
    const node = pointer?.node;
    if (node) return follow(node, () => tips.unpoint(node));
  });

  $effect(() => {
    const node = pressed;
    if (node) return follow(node, () => tips.unpin(node));
  });
</script>

<BitsConfig defaultPortalTo={fullscreen.portalTarget}>
  <Tooltip.Provider>
    <Tooltip.Root open={pointer !== null} onOpenChange={(open) => !open && tips.unpoint()} disableHoverableContent>
      {#if pointer}
        {const hint = $derived(pointer.hint())}
        <Tooltip.Portal>
          <Tooltip.Content
            customAnchor={{ getBoundingClientRect: () => visibleBox(pointer.node) }}
            sideOffset={4}
            collisionPadding={layout.menuPadding}
            class="z-75 flex items-center gap-1.5 {TOOLTIP_CLASS}"
          >
            <span>{pointer.label()}</span>
            {#if hint}
              <span class="text-caption text-faint">{hint}</span>
            {/if}
          </Tooltip.Content>
        </Tooltip.Portal>
      {/if}
    </Tooltip.Root>
  </Tooltip.Provider>
  <TouchTip text={press?.text ?? ""} anchor={press?.anchor ?? null} within={press?.within ?? null} onDismiss={() => tips.unpin()} />
</BitsConfig>
