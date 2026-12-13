<script lang="ts" module>
  import type { ReplyExcerpt, ReplyMark } from "$lib/data/replyTo";

  export interface QuoteLinks {
    excerpt: (id: string) => ReplyExcerpt | null;
    seeking: string | null;
    seek: (reply: ReplyMark) => void;
    view: (reply: ReplyMark) => void;
    reply: ((id: string) => void) | null;
  }
</script>

<script lang="ts">
  import X from "@lucide/svelte/icons/x";
  import { SEPARATOR } from "$lib/data/format";
  import { replyTime } from "$lib/data/replyTo";
  import { replyText } from "$lib/data/userContent";
  import { t } from "$lib/i18n/index.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import { keepFocus } from "$lib/ui/keepFocus";
  import { REMOVE_CLASS } from "../Composer.svelte";

  interface Props {
    reply: ReplyMark;
    excerpt: ReplyExcerpt | null;
    seeking?: boolean;
    onSeek?: (() => void) | null;
    onView?: (() => void) | null;
    onRemove?: (() => void) | null;
    class?: string;
  }

  const {
    reply,
    excerpt,
    seeking = false,
    onSeek = null,
    onView = null,
    onRemove = null,
    class: className = "",
  }: Props = $props();

  const ICON_SIZE = 14;

  const seekable = $derived(!!excerpt && !!onSeek);

  const openView = (event: MouseEvent) => {
    if (!onView) return;
    event.preventDefault();
    event.stopPropagation();
    onView();
  };
</script>

<div class="relative flex min-w-0 items-start gap-2 rounded-md p-1.5 select-none {className}">
  <div class="quote-line min-w-0 flex-1 {excerpt ? '' : 'quote-line-muted'}">
    {#if excerpt}
      <p class="truncate text-body-sm text-faint">
        <span class="text-label-md text-on-surface">{t(excerpt.role === "user" ? "YOU" : "CLAUDE")}</span
        >{#if excerpt.timestamp !== null}{SEPARATOR}{replyTime(excerpt.timestamp)}{/if}
      </p>
      <p class="line-clamp-2 text-body-sm wrap-anywhere text-on-surface-variant">{replyText(reply, excerpt)}</p>
    {:else}
      <p class="text-body-sm text-faint">{t("MESSAGE_UNAVAILABLE")}</p>
    {/if}
  </div>
  {#if seekable}
    <button
      type="button"
      use:keepFocus
      onclick={onSeek}
      oncontextmenu={openView}
      aria-label={t("SCROLL_TO_MESSAGE")}
      class="absolute inset-0 cursor-pointer rounded-md transition-colors hover:bg-hover"
    ></button>
  {/if}
  {#if seeking}
    <span class="flex size-4 shrink-0 items-center justify-center"><CenteredProgress size={ICON_SIZE} stroke={2} /></span>
  {:else if onRemove}
    <button type="button" use:keepFocus onclick={onRemove} aria-label={t("DELETE")} class="relative {REMOVE_CLASS}">
      <X size={ICON_SIZE} />
    </button>
  {/if}
</div>
