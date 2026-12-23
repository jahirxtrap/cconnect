<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import { LIST_HEAD_CLASS } from "$lib/ui/menuSurface";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";

  interface Props {
    label: string;
    count?: string;
    trigger: Snippet;
    tip?: string;
    headerTrailing?: Snippet;
    onOpen?: () => void;
    compact?: boolean;
    wide?: boolean;
    peek?: boolean;
    triggerClass?: string;
    open?: boolean;
    children: Snippet;
  }

  let {
    label,
    count,
    trigger,
    tip,
    headerTrailing,
    onOpen,
    compact = false,
    wide = false,
    peek = false,
    triggerClass,
    open = $bindable(false),
    children,
  }: Props = $props();

  let peeking = $state(false);
  let held = false;

  const hold = () => (held = true);

  $effect(() => {
    const shown = peek;
    untrack(() => {
      if (shown && !open) {
        open = true;
        peeking = true;
        held = false;
      } else if (!shown && peeking) {
        peeking = false;
        if (!held) open = false;
      }
    });
  });
</script>

{#snippet head()}
  <p class={LIST_HEAD_CLASS} onpointerenter={hold}>
    <span class="min-w-0 flex-1 truncate">{label}</span>
    <span class="flex shrink-0 items-center">
      <span class="text-body-sm text-faint {headerTrailing ? 'px-1.5' : ''}">{count}</span>
      {@render headerTrailing?.()}
    </span>
  </p>
{/snippet}

<PopupMenu
  {open}
  onOpenChange={(value) => {
    open = value;
    peeking = false;
    if (value) onOpen?.();
  }}
  {label}
  align="center"
  {wide}
  passive={peeking}
  header={count === undefined ? undefined : head}
>
  {#snippet triggerChild(props)}
    <TooltipIconButton
      label={tip ?? label}
      inheritColor
      class="{triggerClass ?? (compact ? 'size-6' : 'size-8')} [&_svg]:size-auto"
      {...props}
    >
      {@render trigger()}
    </TooltipIconButton>
  {/snippet}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div onpointerenter={hold}>
    {@render children()}
  </div>
</PopupMenu>
