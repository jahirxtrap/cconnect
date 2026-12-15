<script lang="ts">
  import { contextSyntax } from "$lib/design/syntaxScope";
  import { highlight, resolveLang } from "$lib/markdown/highlighter";
  import { windowBackdrop } from "$lib/screens/chat/backdrop.svelte";
  import HeadVeil from "$lib/screens/chat/blocks/HeadVeil.svelte";
  import { stickyHeads } from "$lib/screens/chat/blocks/stickyHeads";
  import CopyButton from "./CopyButton.svelte";
  import { gridHeight } from "./gridHeight";
  import { HSCROLL_CLASS, hscrollbar } from "./scrollbar";

  interface Props {
    code: string;
    lang?: string | null;
    capped?: boolean;
  }

  const { code, lang, capped = false }: Props = $props();

  const PRE_CLASS = "selectable px-2.5 py-2 font-mono text-body-sm";
  const CAPPED_CLASS = "max-h-72 overflow-y-auto";
  const LINE_STYLE = "line-height: var(--chat-line-code)";
  const FILL = "bg-surface-nested";
  const STICKY_Z = 20;

  const syntaxOf = contextSyntax();

  const above = stickyHeads();
  const fills = above ? [...above, FILL] : null;
  const level = above ? above.length : null;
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
    use:gridHeight
    data-block-head
    class="flex items-center pr-0.5 pl-2.5 {headClass}"
    style="{headStyle}padding-top: var(--chat-pad-xs)"
  >
    {#if backed && fills}
      <HeadVeil {fills} />
    {/if}
    <span class="flex-1 text-label-md text-on-surface-variant select-none">{lang || "text"}</span>
    <CopyButton copy={body} tooltip={false} class="size-7 [&_svg]:size-3.5" />
  </div>
  <div data-block-body>
    <pre
      use:hscrollbar={{ touchIndicator: true }}
      style={LINE_STYLE}
      class="{HSCROLL_CLASS} {PRE_CLASS} {capped ? CAPPED_CLASS : ''}">{@render source()}</pre>
  </div>
</div>

{#snippet source()}<code>{#if html}{@html html}{:else}{body}{/if}</code>{/snippet}
