<script lang="ts">
  import type { IconSource } from "./icons";
  import { LIST_HEAD_ACTION_CLASS } from "./menuSurface";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    icon: IconSource;
    label: string;
    onclick: () => void;
  }

  const { icon: Glyph, label, onclick }: Props = $props();
</script>

<TooltipIconButton {label} tooltip={false} class={LIST_HEAD_ACTION_CLASS} {onclick}>
  <Glyph />
</TooltipIconButton>
