<script lang="ts">
  import type { Snippet } from "svelte";
  import { gridHeight } from "$lib/ui/gridHeight";
  import type { IconSource } from "$lib/ui/icons";
  import { windowBackdrop } from "../backdrop.svelte";
  import { insideCard, provideCardFrame } from "./cards";
  import CollapsibleHead from "./CollapsibleHead.svelte";
  import HeadVeil from "./HeadVeil.svelte";
  import type { Running } from "../activityLook";
  import type { HeadStatus, HeadTone } from "./headTones";
  import { provideStickyHeads, stickyHeads } from "./stickyHeads";

  interface Props {
    label: string;
    icon?: IconSource;
    leading?: Snippet<[string]>;
    preview?: string | null;
    previewTail?: boolean;
    previewOpen?: boolean;
    stat?: string | null;
    meta?: Snippet;
    labelOnly?: boolean;
    running?: Running;
    status?: HeadStatus | null;
    tone?: HeadTone;
    bodyClass?: string;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
    onOpen?: (() => void) | null;
    children?: Snippet;
  }

  const {
    label,
    icon: IconComponent,
    leading,
    preview = null,
    previewTail = false,
    previewOpen = false,
    stat = null,
    meta,
    labelOnly = false,
    running = false,
    status = null,
    tone = "process",
    bodyClass = "pt-1",
    expanded = null,
    onToggle = null,
    onOpen = null,
    children,
  }: Props = $props();

  const sticky = stickyHeads();
  provideStickyHeads(false);

  const nested = insideCard();
  provideCardFrame();

  const headClass = sticky ? "group/head sticky top-0 z-20 bg-card data-[stuck]:shadow-sm" : "";

  let localExpanded = $state(false);

  const isExpanded = $derived(expanded ?? localExpanded);
  const opaqueHead = $derived(sticky && isExpanded && windowBackdrop.shown);

  const summary = $derived(isExpanded && label && !previewOpen ? "" : (preview ?? "").replace(/\s+/g, " ").trim());

  const toggle = () => {
    if (onOpen) onOpen();
    else if (onToggle) onToggle();
    else localExpanded = !localExpanded;
  };
</script>

<div data-block class="mx-(--page-inset) overflow-clip rounded-panel {nested ? 'bg-surface-nested' : 'bg-card'}">
  <div use:gridHeight data-block-head class={headClass}>
    {#if opaqueHead}
      <HeadVeil tint={nested ? "bg-surface-nested" : "bg-card"} />
    {/if}
    <CollapsibleHead
      {label}
      icon={IconComponent}
      {leading}
      {summary}
      summaryTail={previewTail}
      {stat}
      {meta}
      {labelOnly}
      {running}
      {status}
      {tone}
      expanded={isExpanded}
      expandable={!onOpen}
      onclick={toggle}
    />
  </div>
  {#if isExpanded && children && !labelOnly}
    <div use:gridHeight data-block-body>
      <div
        class="{bodyClass} px-2.5 pb-2.5 [--page-inset:0px] {nested
          ? '[--color-surface-nested:var(--c-surface-variant)]'
          : ''}"
      >
        {@render children()}
      </div>
    </div>
  {/if}
</div>
