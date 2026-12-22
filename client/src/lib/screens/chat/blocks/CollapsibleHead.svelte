<script lang="ts">
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import ListChevronsDownUp from "@lucide/svelte/icons/list-chevrons-down-up";
  import ListChevronsUpDown from "@lucide/svelte/icons/list-chevrons-up-down";
  import type { Snippet } from "svelte";
  import type { IconSource } from "$lib/ui/icons";
  import { t } from "$lib/i18n/index.svelte";
  import CachedIcon from "$lib/ui/CachedIcon.svelte";
  import LoadingIndicator from "$lib/ui/LoadingIndicator.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { START_ELLIPSIS_CLASS } from "$lib/ui/ellipsis";
  import { runningTone, WAITING_TURN, type Running } from "../activityLook";
  import { HEAD_BUTTON_CLASS, HEAD_STATUS, HEAD_TONES, type HeadStatus, type HeadTone } from "./headTones";

  interface Props {
    label: string;
    icon?: IconSource;
    leading?: Snippet<[string]>;
    summary?: string;
    summaryTail?: boolean;
    stat?: string | null;
    meta?: Snippet;
    labelOnly?: boolean;
    running?: Running;
    status?: HeadStatus | null;
    expanded?: boolean;
    whole?: boolean;
    expandable?: boolean;
    rounded?: boolean;
    tone?: HeadTone;
    onclick?: (() => void) | null;
    onWhole?: (() => void) | null;
  }

  const {
    label,
    icon: IconComponent,
    leading,
    summary = "",
    summaryTail = false,
    stat = null,
    meta,
    labelOnly = false,
    running = false,
    status = null,
    expanded = false,
    whole = false,
    expandable = true,
    rounded = false,
    tone = "process",
    onclick = null,
    onWhole = null,
  }: Props = $props();

  const GLYPH = "size-(--chat-glyph) shrink-0 self-start mt-(--chat-glyph-top)";

  const colors = $derived(HEAD_TONES[tone]);
  const waiting = $derived(running === WAITING_TURN);
  const shownStatus = $derived(waiting ? "waiting" : running ? null : status);
  const mark = $derived(shownStatus && HEAD_STATUS[shownStatus]);
</script>

<button
  type="button"
  disabled={labelOnly}
  onclick={() => onclick?.()}
  class="flex h-(--chat-head) w-full items-center gap-2 px-2.5 text-left transition-colors select-none {rounded
    ? 'rounded-t-panel'
    : ''} {labelOnly ? 'cursor-default' : 'cursor-pointer hover:bg-hover'}"
>
  {#if leading}
    {@render leading(`${GLYPH} ${colors.icon}`)}
  {:else if IconComponent}
    <CachedIcon icon={IconComponent} class="{GLYPH} {colors.icon}" />
  {/if}
  {#if summary && summaryTail}
    <span class="flex min-w-0 flex-1 text-block">
      <span class="shrink-0 {colors.label}">{label}</span>
      <span class="ml-2 min-w-0 text-left whitespace-nowrap {START_ELLIPSIS_CLASS} {colors.preview}"><bdi>{summary}</bdi></span>
    </span>
  {:else}
    <span class="min-w-0 flex-1 truncate text-block {summary ? colors.preview : colors.label}"
      >{#if label}<span class={colors.label}>{label}</span>{/if}{#if summary}<span
          class="{label ? 'ml-2' : ''} {colors.preview}">{summary}</span
        >{/if}</span
    >
  {/if}
  {#if meta}
    <span class="flex shrink-0 items-center gap-2 text-body-sm">{@render meta()}</span>
  {/if}
  {#if stat}
    <span class="shrink-0 text-body-sm text-faint">{stat}</span>
  {/if}
  {#if running && !waiting}
    <LoadingIndicator class="{GLYPH} {runningTone(running)}" />
  {:else if mark}
    <mark.icon
      class="{GLYPH} {mark.color} {waiting ? 'late-enter' : ''}"
      role="img"
      aria-label={t(mark.label)}
    />
  {/if}
  {#if onWhole}
    <span class="w-(--chat-glyph) shrink-0"></span>
  {/if}
  {#if !labelOnly && expandable}
    <CachedIcon icon={expanded ? ChevronDown : ChevronRight} class="{GLYPH} text-faint" />
  {/if}
</button>
{#if onWhole}
  <span class="absolute inset-y-0 right-[calc((var(--spacing)+var(--chat-glyph))*1.5)] flex items-center">
    <TooltipIconButton label={t(whole ? "HIDE_DETAILS" : "SHOW_DETAILS")} class={HEAD_BUTTON_CLASS} onclick={onWhole}>
      <CachedIcon icon={whole ? ListChevronsDownUp : ListChevronsUpDown} />
    </TooltipIconButton>
  </span>
{/if}
