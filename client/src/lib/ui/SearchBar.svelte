<script module lang="ts">
  export const HEADER_SEARCH_CLASS = "w-80";
</script>

<script lang="ts">
  import Search from "@lucide/svelte/icons/search";
  import X from "@lucide/svelte/icons/x";
  import { t } from "$lib/i18n/index.svelte";
  import type { IconSource } from "./icons";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    value: string;
    oninput: (value: string) => void;
    placeholder: string;
    icon?: IconSource;
    autofocus?: boolean;
    large?: boolean;
    bare?: boolean;
    onkeydown?: (event: KeyboardEvent) => void;
    onClose?: (() => void) | null;
    class?: string;
  }

  const {
    value,
    oninput,
    placeholder,
    icon: Icon = Search,
    autofocus = false,
    large = false,
    bare = false,
    onkeydown,
    onClose = null,
    class: className = "",
  }: Props = $props();

  let field = $state<HTMLInputElement | null>(null);

  const clears = $derived(value.length > 0);

  $effect(() => {
    if (autofocus) field?.focus();
  });
</script>

<div
  class="flex {large ? 'h-9' : 'h-8'} min-w-0 items-center gap-2 rounded-md bg-surface-variant pl-2.5 {bare ? 'pr-2.5' : 'pr-1'} {className}"
>
  {#if !bare}
    <Icon size={16} class="shrink-0 text-faint" />
  {/if}
  <input
    bind:this={field}
    {value}
    {placeholder}
    {onkeydown}
    oninput={(event) => oninput((event.currentTarget as HTMLInputElement).value)}
    class="min-w-0 flex-1 bg-transparent text-body-md caret-accent outline-none placeholder:text-faint"
  />
  {#if !bare}
    <span class={['flex', { invisible: !clears && !onClose }]}>
      <TooltipIconButton
        label={t(clears ? "CANCEL" : "CLOSE")}
        tooltip={false}
        enabled={clears || onClose !== null}
        class="size-6"
        onclick={() => (clears ? oninput("") : onClose?.())}
      >
        <X />
      </TooltipIconButton>
    </span>
  {/if}
</div>
