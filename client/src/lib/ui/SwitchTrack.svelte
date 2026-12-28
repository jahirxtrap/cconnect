<script lang="ts">
  interface Props {
    checked: boolean;
  }

  const { checked }: Props = $props();
</script>

<span
  class="inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors {checked ? 'bg-accent' : 'bg-outline-variant'}"
>
  <span
    class="block size-3.5 rounded-full bg-surface transition-transform {checked ? 'translate-x-4.75' : 'translate-x-0.75'}"
  ></span>
</span>
