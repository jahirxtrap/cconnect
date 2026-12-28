<script lang="ts">
  import Type from "@lucide/svelte/icons/type";
  import type { Snippet } from "svelte";
  import { contextSyntax } from "$lib/design/syntaxScope";
  import { t } from "$lib/i18n/index.svelte";
  import { highlight, resolveLang } from "$lib/markdown/highlighter";
  import { windowBackdrop } from "$lib/screens/chat/backdrop.svelte";
  import HeadVeil from "$lib/screens/chat/blocks/HeadVeil.svelte";
  import { stickyHeads } from "$lib/screens/chat/blocks/stickyHeads";
  import CopyButton from "./CopyButton.svelte";
  import { gridHeight } from "./gridHeight";
  import { HSCROLL_CLASS, hscrollbar } from "./scrollbar";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    code: string;
    lang?: string | null;
    capped?: boolean;
    drawn?: Snippet | null;
  }

  const { code, lang, capped = false, drawn = null }: Props = $props();

  let drawing = $state(true);

  const PRE_CLASS = "selectable px-2.5 py-2 font-mono text-body-sm";
  const CAPPED_CLASS = "max-h-72 overflow-y-auto";
  const LINE_STYLE = "line-height: var(--chat-line-code)";
  const FILL = "bg-surface-nested";
  const STICKY_Z = 20;

  const syntaxOf = contextSyntax();

  const above = stickyHeads();
  const fills = above && [...above.fills, FILL];
  const level = above && above.level;
  const headStyle = level === null ? "" : `top: calc(var(--chat-head) * ${level}); z-index: ${STICKY_Z - level}; `;
  const backed = $derived(level !== null && (level > 0 || windowBackdrop.shown));
  const headClass = level === null ? "" : `sticky ${FILL}`;

  const body = $derived(code.replace(/\n+$/, ""));
  const resolved = $derived(resolveLang(lang));

  let html = $state<string | null>(null);

  $effect(() => {
    const language = resolved;
    const syntax = syntaxOf();
    if (!language) {
      html = null;
      return;
    }
    let active = true;
    highlight(body, language, syntax).then(
      (result) => {
        if (active) html = result;
      },
      () => {
        if (active) html = null;
      },
    );
    return () => {
      active = false;
    };
  });
</script>

<div data-code-block data-block class="w-full overflow-clip rounded-panel {FILL}">
  <div
    {@attach gridHeight}
    data-block-head
    class="flex items-center pr-0.5 pl-2.5 {headClass}"
    style="{headStyle}padding-top: var(--chat-pad-xs)"
  >
    {#if backed && fills}
      <HeadVeil {fills} />
    {/if}
    <span class="flex-1 text-label-md text-on-surface-variant select-none">{lang || "text"}</span>
    {#if drawn}
      <TooltipIconButton
        label={t("FORMATTED_VIEW")}
        active={drawing}
        aria-pressed={drawing}
        onclick={() => (drawing = !drawing)}
        class="size-7 [&_svg]:size-3.5"
      >
        <Type />
      </TooltipIconButton>
    {/if}
    <CopyButton copy={body} tooltip={false} class="size-7 [&_svg]:size-3.5" />
  </div>
  <div data-block-body>
    {#if drawn && drawing}
      {@render drawn()}
    {:else}
      {@render written()}
    {/if}
  </div>
</div>

{#snippet written()}
  <pre
    {@attach hscrollbar({ touchIndicator: true })}
    style={LINE_STYLE}
    class="{HSCROLL_CLASS} {PRE_CLASS} {capped ? CAPPED_CLASS : ''}">{@render source()}</pre>
{/snippet}

{#snippet source()}<code>{#if html}{@html html}{:else}{body}{/if}</code>{/snippet}
