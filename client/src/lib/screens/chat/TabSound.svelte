<script lang="ts">
  import { settings } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { soundIn } from "$lib/ui/mediaDeck.svelte";
  import SpeakerIcon from "$lib/ui/SpeakerIcon.svelte";
  import { TAB_CLOSE_CLASS } from "./paneChrome";

  interface Props {
    id: string;
    size: number;
    class: string;
  }

  const { id, size, class: className }: Props = $props();

  const sound = $derived(soundIn(id));
</script>

{#if sound}
  <button
    type="button"
    onpointerdown={(event) => event.stopPropagation()}
    onclick={() => sound.pause()}
    aria-label={t("MEDIA_PAUSE")}
    class="{TAB_CLOSE_CLASS} {className}"
  >
    <SpeakerIcon muted={settings.mediaMuted} volume={settings.mediaVolume} {size} />
  </button>
{/if}
