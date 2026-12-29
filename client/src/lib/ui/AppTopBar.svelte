<script lang="ts" module>
  export const TITLE_CLASS = "truncate text-title-md";
  const SUBTITLE_TYPE = "truncate text-topbar-subtitle";
  export const SUBTITLE_CLASS = `${SUBTITLE_TYPE} text-on-surface-variant`;
</script>

<script lang="ts">
  import type { Snippet } from "svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import BackButton from "./BackButton.svelte";
  import { CopyFeedback } from "./copyFeedback.svelte";
  import { LINK_LOOKS } from "./linkStatus";
  import { middleEllipsis } from "./ellipsis";
  import { PRESS_FADE_MS } from "./press";
  import { SCROLL_ROW_CLASS } from "./scrollbar";
  import ServerDot from "./ServerDot.svelte";

  interface Props {
    title: string;
    subtitle?: string | null;
    subtitleCopy?: { label: string; value: string } | null;
    fileSubtitle?: boolean;
    server?: boolean;
    class?: string;
    style?: string;
    contained?: boolean;
    onBack?: () => void;
    navigationIcon?: Snippet;
    subtitleLeading?: Snippet;
    search?: Snippet;
    controls?: Snippet;
    actions?: Snippet;
    deficit?: number;
  }

  let {
    title,
    subtitle,
    subtitleCopy = null,
    fileSubtitle = false,
    server = false,
    class: className = "",
    style,
    contained = false,
    onBack,
    navigationIcon,
    subtitleLeading,
    search,
    controls,
    actions,
    deficit = $bindable(0),
  }: Props = $props();

  let heading = $state<HTMLElement | null>(null);
  let strip = $state<HTMLElement | null>(null);

  const feedback = new CopyFeedback();

  const look = $derived(serverStatus.link === "connected" ? null : LINK_LOOKS[serverStatus.link]);

  const line = $derived(server ? (look ? t(look.text) : (backend.active?.name ?? null)) : subtitle);

  const overflow = (node: HTMLElement) => Math.max(0, node.scrollWidth - node.clientWidth);

  $effect(() => {
    const label = heading;
    const row = strip;
    if (!label || !row) return;
    const measure = () => (deficit = overflow(label) + overflow(row));
    const resize = new ResizeObserver(measure);
    const watch = () => {
      resize.disconnect();
      resize.observe(label);
      resize.observe(row);
      for (const child of row.children) resize.observe(child);
    };
    const mutation = new MutationObserver(watch);
    mutation.observe(row, { childList: true });
    watch();
    return () => {
      resize.disconnect();
      mutation.disconnect();
    };
  });
</script>

{#snippet serverDot()}
  <ServerDot />
{/snippet}

<header {style} class="flex h-12 shrink-0 items-center pr-2 {onBack || navigationIcon ? 'pl-2' : 'pl-(--page-inset)'} {className}">
  <div class="flex min-w-0 flex-1 items-center gap-1 {contained ? 'mx-auto max-w-3xl' : ''}">
    {#if onBack || navigationIcon}
      <div class="flex shrink-0 items-center">
        {#if onBack}
          <BackButton onclick={onBack} />
        {/if}
        {@render navigationIcon?.()}
      </div>
    {/if}
    <div class="min-w-0 {fileSubtitle ? 'flex-1' : 'shrink'}">
      <p bind:this={heading} class={TITLE_CLASS}>{title}</p>
      {#if line}
        <div class="group/status flex min-w-0 items-center gap-1.5">
          {@render (server ? serverDot : subtitleLeading)?.()}
          {#if subtitleCopy}
            {const id = $derived(subtitleCopy)}
            <button
              type="button"
              title={t("COPY")}
              data-press="off"
              onclick={() => feedback.copy(id.value)}
              style="transition-duration: {PRESS_FADE_MS}ms"
              class="{SUBTITLE_TYPE} min-w-0 cursor-pointer rounded-xs text-left transition-colors {feedback.copied
                ? 'text-on-surface'
                : 'text-on-surface-variant'}"
            >
              <span class={feedback.copied ? "hidden" : "group-hover/status:hidden group-active/status:hidden"}>{line}</span>
              <span class={feedback.copied ? "" : "hidden group-hover/status:inline group-active/status:inline"}>{id.label}</span>
            </button>
          {:else if fileSubtitle}
            <p {@attach middleEllipsis(line)} class={SUBTITLE_CLASS}></p>
          {:else}
            <p class={SUBTITLE_CLASS}>{line}</p>
          {/if}
        </div>
      {/if}
    </div>
    {#if !fileSubtitle}
      <div class="min-w-0 flex-1"></div>
    {/if}
    {#if search || controls || actions}
      <div class="flex items-center gap-2 {search || controls ? 'min-w-0' : 'shrink-0'}">
        {@render search?.()}
        {#if controls}
          <div bind:this={strip} class="{SCROLL_ROW_CLASS} flex min-w-0 items-center gap-2">
            {@render controls()}
          </div>
        {/if}
        {#if actions}
          <div class="flex shrink-0 items-center">{@render actions()}</div>
        {/if}
      </div>
    {/if}
  </div>
</header>
