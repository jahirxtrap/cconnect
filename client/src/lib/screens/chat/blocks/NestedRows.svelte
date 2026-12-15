<script lang="ts">
  import type { ChatMessage, Role } from "$lib/data/chatModels";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import { WAITING_TURN, type Running } from "../activityLook";
  import { thought, type RowRunning } from "../toolRuns";
  import MessageItem from "./MessageItem.svelte";
  import { rowExpansion } from "./rowExpansion";

  interface Props {
    rows: ChatMessage[];
    running: Running;
    labelMode?: ((role: Role) => boolean) | null;
    onSharedLink?: (url: string, filename: string) => void;
    onSharedMenu?: SharedMenuHandler | null;
    runningRow?: RowRunning | null;
  }

  const { rows, running, labelMode = null, onSharedLink, onSharedMenu = null, runningRow = null }: Props = $props();

  const expansion = rowExpansion();

  const lastStarted = $derived(rows.findLast((row) => !row.waiting)?.id);

  const lastRunning = (row: ChatMessage): Running => {
    if (row.waiting) return running && row.result === null && WAITING_TURN;
    return row.id === lastStarted && ((row.role === "thinking" && !thought(row)) || (row.role === "tool" && row.result === null)) ? running : false;
  };
</script>

<div class="flex flex-col">
  {#each rows as row, index (row.id)}
    <MessageItem
      message={row}
      prevRole={rows[index - 1]?.role ?? null}
      nextRole={rows[index + 1]?.role ?? null}
      running={(runningRow ?? lastRunning)(row, index === rows.length - 1)}
      nested
      expanded={expansion ? expansion.isOpen(row.id) : null}
      onToggle={expansion ? () => expansion.toggle(row.id) : null}
      labelMode={labelMode?.(row.role) ?? false}
      {onSharedLink}
      {onSharedMenu}
    />
  {/each}
</div>
