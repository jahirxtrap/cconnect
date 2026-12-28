<script lang="ts">
  import CircleDot from "@lucide/svelte/icons/circle-dot";
  import Square from "@lucide/svelte/icons/square";
  import SquareCheckBig from "@lucide/svelte/icons/square-check-big";
  import type { TodoItem } from "$lib/data/chatModels";
  import { t } from "$lib/i18n/index.svelte";
  import DoneBadge from "$lib/ui/DoneBadge.svelte";
  import { MENU_ICON_SIZE } from "$lib/ui/menuSurface";
  import HeaderListMenu from "./HeaderListMenu.svelte";

  interface Props {
    todos: TodoItem[];
  }

  const { todos }: Props = $props();

  const PIE = 18;
  const FULL_TURN = 360;
  const HALF_TURN = 180;
  const QUARTER_TURN = 90;
  const CENTER = PIE / 2;
  const RADIUS = PIE / 2;

  const done = $derived(todos.filter((todo) => todo.status === "completed").length);
  const running = $derived(todos.filter((todo) => todo.status === "in_progress").length);
  const doneSweep = $derived(todos.length ? (FULL_TURN * done) / todos.length : 0);
  const runningSweep = $derived(todos.length ? (FULL_TURN * running) / todos.length : 0);
  const complete = $derived(todos.length > 0 && done === todos.length);

  const edge = (angle: number) => {
    const radians = ((angle - QUARTER_TURN) * Math.PI) / HALF_TURN;
    return `${CENTER + RADIUS * Math.cos(radians)} ${CENTER + RADIUS * Math.sin(radians)}`;
  };

  const sector = (start: number, sweep: number) =>
    `M ${CENTER} ${CENTER} L ${edge(start)} A ${RADIUS} ${RADIUS} 0 ${sweep > HALF_TURN ? 1 : 0} 1 ${edge(start + sweep)} Z`;
</script>

{#if todos.length}
  <HeaderListMenu label={t("TASKS")} count="{done}/{todos.length}">
    {#snippet trigger()}
      {#if complete}
        <DoneBadge size={PIE} />
      {:else}
        <svg width={PIE} height={PIE} viewBox="0 0 {PIE} {PIE}" class="shrink-0" aria-hidden="true">
          <circle cx={CENTER} cy={CENTER} r={RADIUS} class="fill-on-surface/15" />
          {#if doneSweep > 0}
            <path d={sector(0, doneSweep)} class="fill-accent" />
          {/if}
          {#if runningSweep > 0}
            <path d={sector(doneSweep, runningSweep)} class="fill-on-surface-variant" />
          {/if}
        </svg>
      {/if}
    {/snippet}
    {#each todos as todo, index (index)}
      {const finished = $derived(todo.status === "completed")}
      {const active = $derived(todo.status === "in_progress")}
      <div class="flex min-h-8 items-start gap-2 px-2.5 py-1.5">
        <span class="flex h-5 shrink-0 items-center">
          {#if finished}
            <SquareCheckBig size={MENU_ICON_SIZE} class="text-accent" />
          {:else if active}
            <CircleDot size={MENU_ICON_SIZE} class="text-accent" />
          {:else}
            <Square size={MENU_ICON_SIZE} class="text-on-surface-variant" />
          {/if}
        </span>
        <span
          class="min-w-0 flex-1 text-body-md {finished ? 'text-faint line-through' : ''} {active
            ? 'text-on-surface'
            : ''}"
        >
          {active && todo.activeForm ? todo.activeForm : todo.content}
        </span>
      </div>
    {/each}
  </HeaderListMenu>
{/if}
