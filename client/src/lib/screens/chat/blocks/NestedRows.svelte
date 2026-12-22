<script lang="ts">
  import { untrack } from "svelte";
  import type { ChatMessage, Role } from "$lib/data/chatModels";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import type { Running } from "../activityLook";
  import { rowRunning, startsOpen } from "../toolRuns";
  import { cardFrame, provideCardFrame } from "./cards";
  import { liveCalls } from "./liveCalls";
  import MessageItem from "./MessageItem.svelte";
  import { rowExpansion } from "./rowExpansion";
  import { provideStickyHeads, stickyHeads } from "./stickyHeads";

  interface Props {
    rows: ChatMessage[];
    active: Running;
    attached?: boolean;
    labelMode?: ((role: Role) => boolean) | null;
    onSharedLink?: (url: string, filename: string) => void;
    onSharedMenu?: SharedMenuHandler | null;
  }

  const { rows, active, attached = false, labelMode = null, onSharedLink, onSharedMenu = null }: Props = $props();

  if (untrack(() => attached)) {
    const heads = stickyHeads();
    provideCardFrame({ depth: cardFrame().depth - 1, joins: true });
    provideStickyHeads(heads && { ...heads, fills: heads.fills.slice(0, -1) });
  }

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
      expanded={expansion ? expansion.isOpen(row.id, startsOpen(row)) : null}
      onToggle={expansion ? () => expansion.toggle(row.id, startsOpen(row)) : null}
      labelMode={labelMode?.(row.role) ?? false}
      {onSharedLink}
      {onSharedMenu}
    />
  {/each}
</div>
