<script lang="ts">
  import type { Snippet } from "svelte";
  import { gridHeight } from "$lib/ui/gridHeight";
  import type { IconSource } from "$lib/ui/icons";
  import { windowBackdrop } from "../backdrop.svelte";
  import { cardFrame, provideCardFrame } from "./cards";
  import CollapsibleHead from "./CollapsibleHead.svelte";
  import HeadVeil from "./HeadVeil.svelte";
  import type { Running } from "../activityLook";
  import type { HeadAction, HeadStatus, HeadTone } from "./headTones";
  import { changeInPlace, provideStickyHeads, stickyHeads } from "./stickyHeads";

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
    action?: HeadAction | null;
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
    action = null,
    onToggle = null,
    onOpen = null,
    attached,
    children,
  }: Props = $props();

  const STICKY_Z = 20;

  const { depth, joins } = cardFrame();
  const nested = depth > 0;
  provideCardFrame({ depth: depth + 1, joins: false });

  const fill = nested ? "bg-surface-nested" : "bg-card";
  const innerClass = `[--page-inset:0px] ${nested ? "[--color-surface-nested:var(--c-surface-variant)]" : ""}`;
  const above = stickyHeads();
  const fills = above && [...above.fills, fill];
  const level = above && above.level;
  provideStickyHeads(fills && level !== null ? { fills, level: level + 1 } : null);

  const headStyle = level === null ? undefined : `top: calc(var(--chat-head) * ${level}); z-index: ${STICKY_Z - level}`;

  let localExpanded = $state(false);

  const isExpanded = $derived(expanded ?? localExpanded);
  const leads = $derived(!!attached && !isExpanded);
  const opened = $derived(isExpanded || leads);
  const backed = $derived(level !== null && opened && (level > 0 || windowBackdrop.shown));
  const headClass = $derived(level !== null ? `sticky ${fill}` : `relative ${leads ? fill : ""}`);

  const summary = $derived(isExpanded && label && !previewOpen ? "" : (preview ?? "").replace(/\s+/g, " ").trim());

  const inPlace = changeInPlace();
  let block = $state<HTMLDivElement | null>(null);

  const flip = () => {
    if (onToggle) onToggle();
    else localExpanded = !localExpanded;
  };

  const change = (apply: () => void) => {
    if (inPlace && block) void inPlace(block, apply);
    else apply();
  };

  const toggle = () => {
    if (onOpen) onOpen();
    else if (opened) change(flip);
    else flip();
  };
</script>

<div bind:this={block} data-block class="mx-(--page-inset) overflow-clip {joins ? '' : 'rounded-panel'} {leads ? '' : fill}">
  <div {@attach gridHeight} data-block-head data-own-fill={leads || undefined} class={headClass} style={headStyle}>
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
      action={action && { ...action, run: () => change(action.run) }}
      onclick={toggle}
    />
  </div>
  {#if isExpanded && children && !labelOnly}
    <div {@attach gridHeight} data-block-body>
      <div class="{bodyClass} px-2.5 pb-2.5 {innerClass}">
        {@render children()}
      </div>
    </div>
  {:else if attached}
    <div class="pt-(--chat-gap-xs) [--page-inset:0px]">
      {@render attached()}
    </div>
  {/if}
</div>
