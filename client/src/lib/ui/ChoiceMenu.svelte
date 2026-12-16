<script lang="ts">
  import type { IconSource } from "./icons";
  import MenuItem from "./MenuItem.svelte";
  import MenuOptions from "./MenuOptions.svelte";
  import PopupMenu from "./PopupMenu.svelte";
  import type { SelectOption } from "./SelectDialog.svelte";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    label: string;
    icon: IconSource;
    options: SelectOption[];
    selected: string;
    onSelect: (value: string) => void;
    empty?: string | null;
    enabled?: boolean;
  }

  const { label, icon: IconComponent, options, selected, onSelect, empty = null, enabled = true }: Props = $props();

  let open = $state(false);
</script>

<PopupMenu {open} {label} onOpenChange={(value) => (open = value)}>
  {#snippet triggerChild(props)}
    <TooltipIconButton {label} {enabled} {...props}>
      <IconComponent />
    </TooltipIconButton>
  {/snippet}
  <MenuOptions {options} {selected} {onSelect} />
  {#if !options.length && empty}
    <MenuItem text={empty} enabled={false} />
  {/if}
</PopupMenu>
