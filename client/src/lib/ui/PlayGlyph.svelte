<script lang="ts">
  import Pause from "@lucide/svelte/icons/pause";
  import Play from "@lucide/svelte/icons/play";

  interface Props {
    paused: boolean;
    size?: number;
  }

  const { paused, size }: Props = $props();

  const Glyph = $derived(paused ? Play : Pause);
</script>

<Glyph {size} fill="currentColor" />
