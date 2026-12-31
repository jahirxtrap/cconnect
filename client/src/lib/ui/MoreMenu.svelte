<script lang="ts">
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical";
  import { untrack, type Snippet } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import PopupMenu from "./PopupMenu.svelte";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    side?: "top" | "bottom";
    align?: "start" | "center" | "end";
    tooltip?: boolean;
    active?: boolean;
    enabled?: boolean;
    class?: string;
    children: Snippet;
  }

  const {
    open,
    onOpenChange,
    side,
    align,
    tooltip,
    active,
    enabled,
    class: className,
    children,
  }: Props = $props();

  $effect(() => () => {
    if (untrack(() => open)) onOpenChange(false);
  });
</script>

<PopupMenu {open} {onOpenChange} label={t("MORE_OPTIONS")} {side} {align}>
  {#snippet triggerChild(props)}
    <TooltipIconButton label={t("MORE_OPTIONS")} {tooltip} {active} {enabled} class={className} {...props}>
      <EllipsisVertical />
    </TooltipIconButton>
  {/snippet}
  {@render children()}
</PopupMenu>
