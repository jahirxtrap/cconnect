<script module lang="ts">
  export const TAG_CORNER_CLASS = "absolute right-2 bottom-2 z-10";
</script>

<script lang="ts">
  import { extensionOf } from "$lib/data/paths";
  import { MEDIA_SCRIM_CLASS, ON_MEDIA_CLASS } from "./mediaFrame";

  interface Props {
    name: string;
    onMedia?: boolean;
    class?: string;
  }

  const { name, onMedia = false, class: className = "" }: Props = $props();

  const EXTENSION = /^[a-z\d]{1,6}$/;

  const extension = $derived(extensionOf(name));
</script>

{#if EXTENSION.test(extension)}
  <span
    class="pointer-events-none shrink-0 rounded-full px-2 py-0.5 text-caption font-medium uppercase select-none {onMedia
      ? `${MEDIA_SCRIM_CLASS} ${ON_MEDIA_CLASS}`
      : 'bg-surface-variant text-on-surface'} {className}"
  >
    {extension}
  </span>
{/if}
