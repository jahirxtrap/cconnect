<script lang="ts">
  interface Props {
    text: string;
    description?: string;
    textClass?: string;
  }

  const { text, description = "", textClass = "" }: Props = $props();
</script>

{#if description}
  <span class="flex min-w-0 flex-1 flex-col">
    <span class="truncate text-body-md {textClass}">{text}</span>
    <span class="truncate text-body-sm text-on-surface-variant">{description}</span>
  </span>
{:else}
  <span class="min-w-0 flex-1 truncate text-body-md {textClass}">{text}</span>
{/if}
