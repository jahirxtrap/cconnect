<script lang="ts">
  import Maximize2 from "@lucide/svelte/icons/maximize-2";
  import type { GalleryFile } from "$lib/data/chatModels";
  import { formatMediaTime } from "$lib/data/time";
  import { plainUrl } from "$lib/data/url";
  import { t } from "$lib/i18n/index.svelte";
  import type { Waiting } from "$lib/markdown/cconnectBlock";
  import { mediaHome } from "$lib/platform/nowPlaying";
  import CardPanel from "./CardPanel.svelte";
  import CenteredProgress from "./CenteredProgress.svelte";
  import ExtensionTag from "./ExtensionTag.svelte";
  import ListRow from "./ListRow.svelte";
  import { continueWith, playTrack, reachedIn, stepsOf, type Playlist } from "./mediaDeck.svelte";
  import { AUDIO_BAR_CLASS, documentFrame, MEDIA_FRAME_CLASS, MEDIA_TIME_CLASS, upTo } from "./mediaFrame";
  import MediaPlayer from "./MediaPlayer.svelte";
  import PlayGlyph from "./PlayGlyph.svelte";
  import { CAPPED_HEIGHT_CLASS, ROW_VIEWPORT_CLASS } from "./scrollbar";
  import { ScrollPlace } from "./scrollPlace";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface AudioTrack {
    url: string;
    name: string;
    title?: string;
    duration?: number;
  }

  interface Props {
    tracks: AudioTrack[];
    onOpen: (url: string, filename: string, gallery?: GalleryFile[]) => void;
    waiting?: Waiting;
    compact?: boolean;
  }

  const { tracks, onOpen, waiting, compact = false }: Props = $props();

  const SPINNER = 20;
  const SPINNER_STROKE = 2.5;
  const LIST_CLASS = `${ROW_VIEWPORT_CLASS} -mx-3.5 [--viewport-inset:calc(var(--spacing)*3.5)] ${CAPPED_HEIGHT_CLASS} scrollbar-thin overflow-x-hidden overflow-y-auto`;

  let player = $state<MediaPlayer | null>(null);
  let list = $state<HTMLElement | null>(null);

  const place = new ScrollPlace();

  const home = mediaHome();
  const paused = $derived(player?.isPaused() ?? true);
  const listed = $derived(tracks.length > 1);

  const titleOf = (track: AudioTrack) => track.title || track.name;

  const playlist = $derived<Playlist>({
    id: tracks.map((track) => plainUrl(track.url)).join("\n"),
    tracks: tracks.map((track) => ({ url: track.url, title: titleOf(track), duration: track.duration ?? 0 })),
    home,
  });
  const index = $derived(listed ? reachedIn(playlist) : 0);
  const steps = $derived(stepsOf(playlist, index));
  const current = $derived(tracks[index]);

  $effect(() => {
    const row = list?.children[index];
    if (row) place.show(row);
  });

  const select = (position: number) => {
    if (position === index) player?.toggle();
    else playTrack(playlist, position);
  };

  const expand = () => {
    continueWith(listed ? playlist : null);
    onOpen(
      current.url,
      current.name,
      listed ? tracks.map((track) => ({ url: track.url, name: track.name })) : undefined,
    );
  };
</script>

<div data-shared={listed || waiting ? undefined : current.url} class="select-none" style:width={upTo(documentFrame(compact).width)}>
<CardPanel dense class="gap-1 {MEDIA_FRAME_CLASS}">
  <div class="flex min-w-0 items-center pl-3">
    {#if listed}
      <span class="min-w-0 flex-1 truncate text-label-md text-on-surface-variant">{t("MEDIA_PLAYLIST")}</span>
    {:else}
      <span class="min-w-0 flex-1 truncate text-body-md">{titleOf(current)}</span>
      <ExtensionTag name={current.name} class="ml-2" />
    {/if}
    <span class={waiting ? "invisible contents" : "contents"}>
      <TooltipIconButton label={t("EXPAND")} onclick={expand}>
        <Maximize2 />
      </TooltipIconButton>
    </span>
  </div>
  {#if listed}
    <div bind:this={list} {@attach place.keep} class={LIST_CLASS}>
      {#each tracks as track, position (position)}
        {const playing = $derived(position === index)}
        <div data-shared={track.url}>
        <ListRow title={titleOf(track)} onclick={() => select(position)} class={playing ? "text-accent" : ""}>
          {#snippet leading()}
            <span class="flex size-5 shrink-0 items-center justify-center">
              {#if playing}
                <PlayGlyph {paused} size={16} />
              {:else}
                <span class="text-body-sm text-on-surface-variant tabular-nums">{position + 1}</span>
              {/if}
            </span>
          {/snippet}
          {#snippet trailing()}
            {#if track.duration}
              <span class="pr-2 text-body-sm text-on-surface-variant tabular-nums">{formatMediaTime(track.duration)}</span>
            {/if}
            <ExtensionTag name={track.name} class="mr-1" />
          {/snippet}
        </ListRow>
        </div>
      {/each}
    </div>
  {/if}
  {#if waiting}
    <div role="status" aria-label={waiting.text} class={AUDIO_BAR_CLASS}>
      <span class="flex size-8 shrink-0 items-center justify-center">
        <CenteredProgress size={SPINNER} stroke={SPINNER_STROKE} />
      </span>
      <span class="{MEDIA_TIME_CLASS} text-on-surface-variant">{waiting.elapsed || ""}</span>
    </div>
  {:else}
    {#key `${index} ${current.url}`}
      <MediaPlayer
        bind:this={player}
        url={current.url}
        kind="audio"
        spot={listed ? { playlist, at: index } : null}
        title={titleOf(current)}
        onprevious={steps.previous}
        onnext={steps.next}
        duration={current.duration}
      />
    {/key}
  {/if}
</CardPanel>
</div>
