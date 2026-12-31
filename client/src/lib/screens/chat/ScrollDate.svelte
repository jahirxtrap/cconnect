<script lang="ts">
  import { onMount } from "svelte";
  import { dayIndex, formatDay, formatDayShort } from "$lib/data/time";
  import LoadingIndicator from "$lib/ui/LoadingIndicator.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";

  interface Props {
    at: number;
    times: number[];
    seeking: boolean;
    onTimes: () => void;
    onPick: (at: number) => void;
  }

  const { at, times, seeking, onTimes, onPick }: Props = $props();

  let open = $state(false);
  let button = $state<HTMLButtonElement | null>(null);

  const days = $derived(
    times.toSorted((a, b) => a - b).filter((time, index, sorted) => !index || dayIndex(time) !== dayIndex(sorted[index - 1])),
  );

  const toggle = (next: boolean) => {
    open = next;
    if (next) onTimes();
  };

  onMount(() => onTimes());
</script>

<PopupMenu {open} onOpenChange={toggle} side="top" align="end" anchor={button?.parentElement}>
  {#snippet triggerChild(props)}
    <button
      bind:this={button}
      type="button"
      {...props}
      class="flex h-8 cursor-pointer items-center gap-1.5 rounded-full pr-1 pl-3 text-label-sm whitespace-nowrap transition-colors hover:text-on-surface"
    >
      {#if seeking}
        <LoadingIndicator size={14} />
      {/if}
      {formatDayShort(at)}
    </button>
  {/snippet}
  {#each days as day (dayIndex(day))}
    <MenuItem text={formatDay(day)} selected={dayIndex(day) === dayIndex(at)} onclick={() => onPick(day)} />
  {/each}
</PopupMenu>
