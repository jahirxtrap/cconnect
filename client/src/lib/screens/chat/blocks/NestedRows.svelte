<script lang="ts">
  import type { ChatMessage, Role } from "$lib/data/chatModels";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import type { Running } from "../activityLook";
  import { rowRunning } from "../toolRuns";
  import { liveCalls } from "./liveCalls";
  import MessageItem from "./MessageItem.svelte";
  import { rowExpansion } from "./rowExpansion";

  interface Props {
    rows: ChatMessage[];
    active: Running;
    labelMode?: ((role: Role) => boolean) | null;
    onSharedLink?: (url: string, filename: string) => void;
    onSharedMenu?: SharedMenuHandler | null;
  }

  const { rows, active, labelMode = null, onSharedLink, onSharedMenu = null }: Props = $props();

  const expansion = rowExpansion();
  const live = liveCalls();
  const runningRow = $derived(rowRunning(live().calls, live().backgroundIds, active));
</script>

<div class="flex flex-col">
  {#each rows as row, index (row.id)}
    <MessageItem
      message={row}
      prevRole={rows[index - 1]?.role ?? null}
      nextRole={rows[index + 1]?.role ?? null}
      running={runningRow(row, index === rows.length - 1)}
      nested
      expanded={expansion ? expansion.isOpen(row.id) : null}
      onToggle={expansion ? () => expansion.toggle(row.id) : null}
      labelMode={labelMode?.(row.role) ?? false}
      {onSharedLink}
      {onSharedMenu}
    />
  {/each}
</div>
