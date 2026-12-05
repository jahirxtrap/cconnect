<script lang="ts">
  import Check from "@lucide/svelte/icons/check";

  interface Props {
    size?: number;
  }

  const { size = 18 }: Props = $props();
</script>

<span class="inline-flex shrink-0 items-center justify-center rounded-full bg-accent" style="width: {size}px; height: {size}px">
  <Check size={Math.round((size * 2) / 3)} class="text-on-accent [stroke-width:2.6]" />
</span>
