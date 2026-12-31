<script lang="ts">
  import { untrack } from "svelte";
  import FastForward from "@lucide/svelte/icons/fast-forward";
  import Gauge from "@lucide/svelte/icons/gauge";
  import Maximize from "@lucide/svelte/icons/maximize";
  import Minimize from "@lucide/svelte/icons/minimize";
  import Play from "@lucide/svelte/icons/play";
  import Rewind from "@lucide/svelte/icons/rewind";
  import Volume2 from "@lucide/svelte/icons/volume-2";
  import { formatDecimal, formatPercent, linkedFileName } from "$lib/data/format";
  import { settings } from "$lib/data/settings.svelte";
  import { formatMediaTime } from "$lib/data/time";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { isTouch } from "$lib/platform";
  import { fullscreen } from "$lib/platform/fullscreen.svelte";
  import { mediaHome } from "$lib/platform/nowPlaying";
  import { mediaDuration } from "$lib/services/mediaDuration";
  import { imageSrc, type FileFailure } from "$lib/services/mediaSource";
  import { audioCoverOf, videoStillOf } from "$lib/services/sharedApi";
  import CenteredProgress from "./CenteredProgress.svelte";
  import ExtensionTag from "./ExtensionTag.svelte";
  import { deckOf, type DeckHolder, type MediaKind, type PlaylistSpot } from "./mediaDeck.svelte";
  import { AUDIO_BAR_CLASS, MEDIA_FADE_CLASS, MEDIA_SCRIM_CLASS, MEDIA_TIME_CLASS, ON_MEDIA_CLASS } from "./mediaFrame";
  import MenuItem from "./MenuItem.svelte";
  import MenuSlider from "./MenuSlider.svelte";
  import PlayGlyph from "./PlayGlyph.svelte";
  import PopupMenu from "./PopupMenu.svelte";
  import { ROUND_ACCENT_CLASS } from "./roundButton";
  import Slider from "./Slider.svelte";
  import SpeakerIcon from "./SpeakerIcon.svelte";
  import ZoomPane from "./ZoomPane.svelte";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    url: string;
    kind: MediaKind;
    spot?: PlaylistSpot | null;
    title?: string;
    artist?: string;
    onprevious?: (() => void) | null;
    onnext?: (() => void) | null;
    poster?: string | null;
    duration?: number | null;
    lazy?: boolean;
    front?: boolean;
    stage?: boolean;
    zoomable?: boolean;
    active?: boolean;
    autoplay?: boolean;
    tag?: string;
    onerror?: (failure: FileFailure) => void;
    onPosterError?: () => void;
    onended?: () => void;
    class?: string;
  }

  const {
    url,
    kind,
    spot,
    title = "",
    artist = "",
    onprevious = null,
    onnext = null,
    poster = null,
    duration: given = null,
    lazy = false,
    front = false,
    stage = false,
    zoomable = false,
    active = true,
    autoplay = false,
    tag = "",
    onerror,
    onPosterError,
    onended,
    class: className = "",
  }: Props = $props();

  const RATES = [0.5, 0.75, 1, 1.25, 1.5, 2];
  const SKIP_SECONDS = 10;
  const NUDGE_SECONDS = 5;
  const SEEK_STEP = 0.1;
  const VOLUME_STEP = 0.01;
  const CONTROLS_IDLE_MS = 2500;
  const VOLUME_OPTIONS = Array.from({ length: Math.round(1 / VOLUME_STEP) + 1 }, (_, step) => ({
    value: String(step),
    label: formatPercent(step * VOLUME_STEP),
  }));

  let frame = $state<HTMLDivElement | null>(null);
  let known = $state<number | null>(null);
  let still = $state<HTMLImageElement | null>(null);
  let pictured = $state<string | null>(null);
  let awake = $state(true);
  let speedOpen = $state(false);
  let volumeOpen = $state(false);
  let zoom = $state<ZoomPane | null>(null);
  let wasExpanded = false;
  let woke = $state(0);
  let barWidth = $state(0);

  const holder: DeckHolder = {
    seat: null,
    home: mediaHome(),
    get barWidth() {
      return shown ? barWidth : 0;
    },
    get ended() {
      return onended ?? null;
    },
  };

  const deck = $derived(deckOf(url, kind, spot));
  const leading = $derived(deck.leader === holder);
  const video = $derived(kind === "video");
  const paused = $derived(deck.paused || (video && !leading));
  const current = $derived(deck.current);
  const rate = $derived(deck.rate);
  const offered = $derived(deck.proven || lazy || pictured !== null);
  const volume = $derived(settings.mediaVolume);
  const muted = $derived(settings.mediaMuted);
  const duration = $derived(Number.isFinite(deck.length) && deck.length > 0 ? deck.length : (known ?? given ?? 0));
  const loaded = $derived(deck.ranges.find((range) => range.start <= current && current <= range.end)?.end ?? null);
  const expanded = $derived(fullscreen.holds(frame));
  const shown = $derived(!video || paused || awake || speedOpen || volumeOpen);
  const canExpand = $derived(video && deck.media !== null && fullscreen.supported(deck.media as HTMLVideoElement));
  const artwork = $derived((video ? videoStillOf(url) : audioCoverOf(url)) ?? null);

  export const isPaused = () => paused;

  export const isOffered = () => offered;

  $effect(() => {
    const held = deck;
    return untrack(() => held.open());
  });

  $effect(() => {
    if (!lazy) deck.eager = true;
  });

  $effect(() => {
    const held = deck;
    if (active) return untrack(() => held.join(holder, front));
  });

  $effect(() => {
    void url;
    const held = deck;
    untrack(() => (held.checks += 1));
  });

  $effect(() => {
    const failure = deck.failure;
    if (failure) untrack(() => onerror?.(failure));
  });

  $effect(() => {
    if (!leading) return;
    deck.about = { title: title || linkedFileName(url), artist, artwork, duration: known ?? given ?? 0, previous: onprevious, next: onnext };
  });

  $effect(() => {
    if (shown && leading) untrack(() => deck.tick());
  });

  $effect(() => {
    if (autoplay && active) untrack(() => deck.cue());
  });

  const seat = (node: HTMLElement) => {
    holder.seat = node;
    return () => {
      holder.seat = null;
    };
  };

  const rateText = (value: number) => `${formatDecimal(value, 2, 0)}×`;

  $effect(() => {
    const now = expanded;
    if (wasExpanded && !now) untrack(() => zoom?.reset());
    wasExpanded = now;
  });

  $effect(() => {
    const held = frame;
    return () => {
      if (fullscreen.holds(held)) void fullscreen.leave();
    };
  });

  $effect(() => {
    if (!video || !lazy) return;
    let active = true;
    void mediaDuration(url).then((seconds) => {
      if (active) known = seconds;
    });
    return () => {
      active = false;
    };
  });

  $effect(() => {
    if (!awake || paused) return;
    void woke;
    const timer = setTimeout(() => (awake = false), CONTROLS_IDLE_MS);
    return () => clearTimeout(timer);
  });

  const wake = () => {
    awake = true;
    woke += 1;
  };

  $effect(() => {
    if (!paused) untrack(wake);
  });

  const sleep = () => (awake = false);

  const missPicture = () => {
    pictured = null;
    onPosterError?.();
  };

  export function toggle() {
    if (!paused) {
      deck.pause();
      return;
    }
    deck.lead(holder);
    deck.play();
  }

  const setVolume = (value: number) => {
    settings.mediaVolume = value;
    settings.mediaMuted = value === 0;
  };

  const toggleMute = () => (settings.mediaMuted = !settings.mediaMuted);

  const isUpright = async (video: HTMLVideoElement): Promise<boolean> => {
    if (video.videoWidth) return video.videoHeight > video.videoWidth;
    if (still?.naturalWidth) return still.naturalHeight > still.naturalWidth;
    deck.eager = true;
    await new Promise((resolve) => {
      for (const type of ["loadedmetadata", "error"]) video.addEventListener(type, resolve, { once: true });
    });
    return video.videoHeight >= video.videoWidth;
  };

  const expand = () => {
    const media = deck.media as HTMLVideoElement | null;
    if (frame && media) void fullscreen.toggle(frame, media, () => isUpright(media)).catch(() => {});
  };

  const KEYS: Record<string, () => void> = {
    " ": toggle,
    k: toggle,
    ArrowLeft: () => deck.skip(-NUDGE_SECONDS),
    ArrowRight: () => deck.skip(NUDGE_SECONDS),
    m: toggleMute,
    f: () => canExpand && expand(),
  };

  const press = (event: KeyboardEvent) => {
    const action = KEYS[event.key.length === 1 ? event.key.toLowerCase() : event.key];
    if (!action || event.ctrlKey || event.metaKey || event.altKey) return;
    if ((event.target as HTMLElement).closest("button, input")) return;
    event.preventDefault();
    event.stopPropagation();
    action();
    wake();
  };

  const tapSurface = (event: MouseEvent) => {
    if ((event as PointerEvent).pointerType !== "touch") {
      toggle();
      return;
    }
    if (shown && !paused) sleep();
    else wake();
  };
</script>

{#snippet speed(onMedia: boolean)}
  <PopupMenu open={speedOpen} onOpenChange={(value) => (speedOpen = value)} label={t("MEDIA_SPEED")} side="top">
    {#snippet triggerChild(props)}
      <TooltipIconButton label={t("MEDIA_SPEED")} {onMedia} active={rate !== 1} {...props}>
        <Gauge />
      </TooltipIconButton>
    {/snippet}
    {#each RATES as option (option)}
      <MenuItem text={rateText(option)} selected={option === rate} onclick={() => (deck.rate = option)} />
    {/each}
  </PopupMenu>
{/snippet}

{#snippet volumeMenu(onMedia: boolean)}
  <PopupMenu open={volumeOpen} onOpenChange={(value) => (volumeOpen = value)} label={t("MEDIA_VOLUME")} side="top">
    {#snippet triggerChild(props)}
      <TooltipIconButton label={t("MEDIA_VOLUME")} {onMedia} {...props}>
        <SpeakerIcon {muted} {volume} />
      </TooltipIconButton>
    {/snippet}
    <MenuSlider
      text={t("MEDIA_VOLUME")}
      icon={Volume2}
      options={VOLUME_OPTIONS}
      selected={String(muted ? 0 : Math.round(volume / VOLUME_STEP))}
      onPick={(step) => setVolume(Number(step) * VOLUME_STEP)}
    />
  </PopupMenu>
{/snippet}

{#snippet speaker(onMedia: boolean)}
  {#if isTouch}
    {@render volumeMenu(onMedia)}
  {:else}
    <span class="contents @sm:hidden">{@render volumeMenu(onMedia)}</span>
    <span class="hidden @sm:contents">
      <TooltipIconButton label={muted ? t("MEDIA_UNMUTE") : t("MEDIA_MUTE")} {onMedia} onclick={toggleMute}>
        <SpeakerIcon {muted} {volume} />
      </TooltipIconButton>
      <span class="flex w-16">
        <Slider value={muted ? 0 : volume} max={1} step={VOLUME_STEP} showValue={false} onChange={setVolume} class="w-full" />
      </span>
    </span>
  {/if}
{/snippet}

{#snippet seekBar()}
  <Slider
    value={current}
    max={duration || 1}
    step={SEEK_STEP}
    pending={duration === 0}
    showValue={false}
    loaded={duration > 0 ? loaded : null}
    tipOf={duration > 0 && shown ? formatMediaTime : null}
    onChange={(seconds) => deck.seek(seconds)}
    bind:width={barWidth}
    class="min-w-0 flex-1"
  />
{/snippet}

{#if video}
  <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
  <div
    bind:this={frame}
    data-media-player
    tabindex="0"
    role="region"
    aria-label={t("MEDIA_PLAYER")}
    onkeydown={press}
    onpointermove={(event) => event.pointerType !== "touch" && wake()}
    onpointerleave={(event) => event.pointerType !== "touch" && !paused && sleep()}
    class="@container relative flex min-h-0 min-w-0 flex-1 items-center justify-center overflow-hidden outline-none {expanded
      ? 'bg-black'
      : ''} {className}"
  >
    <div style={expanded ? fullscreen.stage : null} class="absolute inset-0 flex items-center justify-center">
      <ZoomPane bind:this={zoom} active={zoomable || expanded} doubleTap={false} class="size-full">
        <div
          {@attach seat}
          role="presentation"
          onclick={tapSurface}
          ondblclick={() => canExpand && expand()}
          class="contents"
        ></div>

        {#if poster && !deck.started}
          <img
            bind:this={still}
            {@attach imageSrc(() => ({ url: poster, onload: () => (pictured = poster), onerror: missPicture }))}
            alt=""
            draggable="false"
            class="pointer-events-none absolute inset-0 size-full object-contain {pictured === poster ? '' : 'invisible'}"
          />
        {/if}
      </ZoomPane>

      {#if !offered || (deck.waiting && !paused)}
        <CenteredProgress class="pointer-events-none absolute inset-0" />
      {:else if paused}
        <button
          type="button"
          aria-label={t("MEDIA_PLAY")}
          onclick={toggle}
          class="absolute inline-flex size-14 cursor-pointer items-center justify-center rounded-full {MEDIA_SCRIM_CLASS} {ON_MEDIA_CLASS}"
        >
          <Play size={28} fill="currentColor" />
        </button>
      {/if}

      <div
        class="absolute inset-x-0 bottom-0 flex flex-col px-2 pt-8 pb-1 transition-opacity {MEDIA_FADE_CLASS} {offered
          ? ''
          : 'invisible'} {shown ? '' : 'pointer-events-none opacity-0'}"
      >
        <div class="px-1">{@render seekBar()}</div>
        <div class="flex min-w-0 items-center gap-0.5">
          <TooltipIconButton label={paused ? t("MEDIA_PLAY") : t("MEDIA_PAUSE")} onMedia onclick={toggle}>
            <PlayGlyph {paused} />
          </TooltipIconButton>
          {@render speaker(true)}
          <span class="ml-1 min-w-0 truncate {MEDIA_TIME_CLASS} {ON_MEDIA_CLASS}">
            {formatMediaTime(current)} / {formatMediaTime(duration)}
          </span>
          <span class="flex-1"></span>
          {#if tag}
            <ExtensionTag name={tag} onMedia class="mr-1" />
          {/if}
          <span class="hidden @2xs:contents">{@render speed(true)}</span>
          {#if canExpand}
            <TooltipIconButton
              label={expanded ? t("MEDIA_EXIT_FULLSCREEN") : t("FULL_SCREEN")}
              onMedia
              onclick={expand}
            >
              {#if expanded}
                <Minimize />
              {:else}
                <Maximize />
              {/if}
            </TooltipIconButton>
          {/if}
        </div>
      </div>
    </div>
  </div>
{:else}
  <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
  <div
    data-media-player
    tabindex="0"
    role="region"
    aria-label={t("MEDIA_PLAYER")}
    onkeydown={press}
    class="@container flex min-w-0 flex-col outline-none {className}"
  >
    {#if stage}
      <div class="flex min-w-0 items-center gap-2">
        <span class="{MEDIA_TIME_CLASS} text-on-surface-variant">{formatMediaTime(current)}</span>
        {@render seekBar()}
        <span class="{MEDIA_TIME_CLASS} text-on-surface-variant">{formatMediaTime(duration)}</span>
      </div>
      <div class="mt-3 grid grid-cols-[1fr_auto_1fr] items-center">
        <div class="flex items-center gap-0.5">
          {@render speaker(false)}
        </div>
        <div class="flex items-center gap-3">
          <TooltipIconButton label={plural("MEDIA_BACK", SKIP_SECONDS)} onclick={() => deck.skip(-SKIP_SECONDS)} class="size-10">
            <Rewind fill="currentColor" />
          </TooltipIconButton>
          <button
            type="button"
            aria-label={paused ? t("MEDIA_PLAY") : t("MEDIA_PAUSE")}
            onclick={toggle}
            class="{ROUND_ACCENT_CLASS} size-14"
          >
            <PlayGlyph {paused} size={26} />
          </button>
          <TooltipIconButton label={plural("MEDIA_FORWARD", SKIP_SECONDS)} onclick={() => deck.skip(SKIP_SECONDS)} class="size-10">
            <FastForward fill="currentColor" />
          </TooltipIconButton>
        </div>
        <div class="flex items-center justify-end gap-0.5">
          {@render speed(false)}
        </div>
      </div>
    {:else}
      <div class={AUDIO_BAR_CLASS}>
        <button
          type="button"
          aria-label={paused ? t("MEDIA_PLAY") : t("MEDIA_PAUSE")}
          onclick={toggle}
          class={ROUND_ACCENT_CLASS}
        >
          <PlayGlyph {paused} size={16} />
        </button>
        <span class="{MEDIA_TIME_CLASS} text-on-surface-variant">
          {formatMediaTime(current)} / {formatMediaTime(duration)}
        </span>
        {@render seekBar()}
        <div class="flex shrink-0 items-center gap-0.5">
          {@render speaker(false)}
          <span class="hidden @2xs:contents">{@render speed(false)}</span>
        </div>
      </div>
    {/if}
  </div>
{/if}
