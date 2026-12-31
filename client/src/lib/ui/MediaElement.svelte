<script lang="ts">
  import { untrack } from "svelte";
  import { settings } from "$lib/data/settings.svelte";
  import { playedSrc } from "$lib/services/mediaStream";
  import type { MediaDeck } from "./mediaDeck.svelte";

  interface Props {
    deck: MediaDeck;
  }

  const { deck }: Props = $props();

  const source = playedSrc(() => ({
    url: deck.file,
    eager: deck.eager,
    checks: deck.checks,
    onerror: (failure) => deck.refuse(failure),
    onrenewed: () => deck.renew(),
  }));

  const resumed = (media: HTMLMediaElement) => {
    media.currentTime = untrack(() => deck.current);
  };

  const settle = () => (deck.waiting = false);

  const heard = {
    onloadedmetadata: () => deck.loaded(),
    onprogress: () => deck.fetched(),
    onsuspend: () => deck.idled(),
    onwaiting: () => (deck.waiting = true),
    onplaying: () => deck.played(),
    oncanplay: settle,
    onpause: settle,
    ontimeupdate: () => deck.tick(),
    onseeked: () => deck.sought(),
    onended: () => deck.ended(),
  };

  const preload = $derived(deck.eager ? "metadata" : "none");

  $effect(() => {
    void [deck.paused, deck.rate, deck.duration, deck.about];
    untrack(() => deck.report());
  });
</script>

{#if deck.kind === "audio"}
  <audio
    bind:this={deck.media}
    {@attach resumed}
    {@attach source}
    {preload}
    bind:paused={deck.paused}
    bind:duration={deck.length}
    bind:buffered={deck.ranges}
    bind:volume={() => settings.mediaVolume, (value) => (settings.mediaVolume = value)}
    bind:muted={() => settings.mediaMuted, (value) => (settings.mediaMuted = value)}
    bind:playbackRate={deck.rate}
    {...heard}
  ></audio>
{:else}
  <video
    bind:this={deck.media}
    {@attach resumed}
    {@attach source}
    {preload}
    playsinline
    bind:paused={deck.paused}
    bind:duration={deck.length}
    bind:buffered={deck.ranges}
    bind:volume={() => settings.mediaVolume, (value) => (settings.mediaVolume = value)}
    bind:muted={() => settings.mediaMuted, (value) => (settings.mediaMuted = value)}
    bind:playbackRate={deck.rate}
    {...heard}
    class="size-full object-contain"
  ></video>
{/if}
