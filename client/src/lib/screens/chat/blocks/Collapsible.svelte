<script lang="ts">
  import type { Snippet } from "svelte";
  import { gridHeight } from "$lib/ui/gridHeight";
  import type { IconSource } from "$lib/ui/icons";
  import { windowBackdrop } from "../backdrop.svelte";
  import { cardFrame, provideCardFrame } from "./cards";
  import CollapsibleHead from "./CollapsibleHead.svelte";
  import HeadVeil from "./HeadVeil.svelte";
  import type { Running } from "../activityLook";
  import type { HeadStatus, HeadTone } from "./headTones";
  import { collapseInPlace, provideStickyHeads, stickyHeads } from "./stickyHeads";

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
    attached?: Snippet;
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
    attached,
    children,
  }: Props = $props();

  const STICKY_Z = 20;

  const frame = cardFrame();
  const nested = frame !== null;
  const joins = frame === "attached";
  provideCardFrame("card");

  const fill = nested ? "bg-surface-nested" : "bg-card";
  const innerClass = `[--page-inset:0px] ${nested ? "[--color-surface-nested:var(--c-surface-variant)]" : ""}`;
  const above = stickyHeads();
  const fills = above && [...above.fills, fill];
  const level = above && above.level;
  provideStickyHeads(fills && level !== null ? { fills, level: level + 1 } : null);

  const headStyle = level === null ? undefined : `top: calc(var(--chat-head) * ${level}); z-index: ${STICKY_Z - level}`;

  let localExpanded = $state(false);

  const isExpanded = $derived(expanded ?? localExpanded);
  const pins = $derived(level !== null && !(attached && (!isExpanded || labelOnly)));
  const backed = $derived(pins && isExpanded && (!!level || windowBackdrop.shown));
  const headClass = $derived(pins ? `sticky ${fill}` : "");

  const summary = $derived(isExpanded && label && !previewOpen ? "" : (preview ?? "").replace(/\s+/g, " ").trim());

  const inPlace = collapseInPlace();
  let block = $state<HTMLDivElement | null>(null);

  const flip = () => {
    if (onToggle) onToggle();
    else localExpanded = !localExpanded;
  };

  const toggle = () => {
    if (onOpen) onOpen();
    else if (isExpanded && inPlace && block) void inPlace(block, flip);
    else flip();
  };
</script>

<div bind:this={block} data-block class="mx-(--page-inset) overflow-clip {joins ? '' : 'rounded-panel'} {fill}">
  <div use:gridHeight data-block-head class={headClass} style={headStyle}>
    {#if backed && fills}
      <HeadVeil {fills} rounded={!joins} />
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
      rounded={backed && !joins}
      onclick={toggle}
    />
  </div>
  {#if isExpanded && children && !labelOnly}
    <div use:gridHeight data-block-body>
      <div class="{bodyClass} px-2.5 pb-2.5 {innerClass}">
        {@render children()}
      </div>
    </div>
  {:else if attached}
    <div class={innerClass}>
      {@render attached()}
    </div>
  {/if}
</div>
