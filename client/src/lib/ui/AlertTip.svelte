<script lang="ts">
  import CircleAlert from "@lucide/svelte/icons/circle-alert";
  import DetailTip from "./DetailTip.svelte";

  interface Props {
    label: string;
    text: string;
    onSeen?: (() => void) | null;
  }

  const { label, text, onSeen = null }: Props = $props();

  const ICON_SIZE = 18;
</script>

<DetailTip
  {label}
  onClosed={onSeen}
  class="no-callout inline-flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-full text-red hover:bg-hover"
  tipClass="max-w-80 whitespace-pre-line"
>
  {#snippet trigger()}
    <CircleAlert size={ICON_SIZE} />
  {/snippet}
  {text}
</DetailTip>
