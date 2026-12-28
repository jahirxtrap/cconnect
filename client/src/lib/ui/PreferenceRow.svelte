<script lang="ts">
  import type { Snippet } from "svelte";
  import ErrorText from "./ErrorText.svelte";
  import type { IconSource } from "./icons";
  import Pressable from "./Pressable.svelte";
  import {
    PREFERENCE_BODY_INSET,
    PREFERENCE_ICON_SIZE,
    PREFERENCE_ROW_CLASS,
    PREFERENCE_TRAILING_CLASS,
  } from "./preferenceRow";
  import SwitchTrack from "./SwitchTrack.svelte";

  interface Props {
    icon: IconSource;
    title: string;
    accent?: boolean;
    summary?: string | null;
    alert?: string | null;
    enabled?: boolean;
    flash?: boolean;
    checked?: boolean;
    onclick?: () => void;
    trailing?: Snippet;
    children?: Snippet;
  }

  const {
    icon: IconComponent,
    title,
    accent = false,
    summary,
    alert,
    enabled = true,
    flash = false,
    checked,
    onclick,
    trailing,
    children,
  }: Props = $props();

  const stateClass = $derived(`${enabled ? "" : "opacity-40"} ${flash ? "flash-highlight" : ""}`);
</script>

{#snippet aside()}
  {@render trailing?.()}
  {#if checked !== undefined}
    <SwitchTrack {checked} />
  {/if}
{/snippet}

{#snippet row()}
  <Pressable
    {onclick}
    {enabled}
    {checked}
    trailing={trailing || checked !== undefined ? aside : undefined}
    trailingClass={PREFERENCE_TRAILING_CLASS}
    class="{PREFERENCE_ROW_CLASS} {children ? '' : stateClass}"
  >
    <IconComponent size={PREFERENCE_ICON_SIZE} class="shrink-0 {accent ? 'text-accent' : 'text-on-surface-variant'}" />
    <div class="min-w-0 flex-1">
      <p class="truncate text-item-title">{title}</p>
      {#if summary}
        <p class="truncate text-body-sm text-on-surface-variant">{summary}</p>
      {/if}
      {#if alert}
        <ErrorText text={alert} />
      {/if}
    </div>
  </Pressable>
{/snippet}

{#if children}
  <div class="rounded-md {stateClass}">
    {@render row()}
    <div style="padding-left: {PREFERENCE_BODY_INSET}" class="pr-3 pb-3">{@render children()}</div>
  </div>
{:else}
  {@render row()}
{/if}
