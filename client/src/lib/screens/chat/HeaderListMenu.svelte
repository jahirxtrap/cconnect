<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import { LIST_HEAD_CLASS } from "$lib/ui/menuSurface";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";

  interface Props {
    label: string;
    count: string;
    trigger: Snippet;
    tip?: string;
    headerTrailing?: Snippet;
    onOpen?: () => void;
    compact?: boolean;
    peek?: boolean;
    triggerClass?: string;
    children: Snippet;
  }

  const {
    label,
    count,
    trigger,
    tip,
    headerTrailing,
    onOpen,
    compact = false,
    peek = false,
    triggerClass,
    children,
  }: Props = $props();

  let open = $state(false);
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

<PopupMenu
  {open}
  onOpenChange={(value) => {
    open = value;
    peeking = false;
    if (value) onOpen?.();
  }}
  {label}
  align="center"
  passive={peeking}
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
  {#snippet header()}
    <p class={LIST_HEAD_CLASS} onpointerenter={hold}>
      <span class="min-w-0 flex-1 truncate">{label}</span>
      <span class="flex shrink-0 items-center">
        <span class="text-body-sm text-faint {headerTrailing ? 'px-1.5' : ''}">{count}</span>
        {@render headerTrailing?.()}
      </span>
    </p>
  {/snippet}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div onpointerenter={hold}>
    {@render children()}
  </div>
</PopupMenu>
