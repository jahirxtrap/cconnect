<script lang="ts">
  import type { ChatMessage, Role } from "$lib/data/chatModels";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import type { Running } from "../activityLook";
  import type { RowRunning } from "../toolRuns";
  import MessageItem from "./MessageItem.svelte";

  interface Props {
    rows: ChatMessage[];
    running: Running;
    labelMode?: ((role: Role) => boolean) | null;
    onSharedLink?: (url: string, filename: string) => void;
    onSharedMenu?: SharedMenuHandler | null;
    runningRow?: RowRunning | null;
  }

  const { rows, running, labelMode = null, onSharedLink, onSharedMenu = null, runningRow = null }: Props = $props();

  const lastRunning = (row: ChatMessage, last: boolean): Running =>
    last && (row.role === "thinking" || (row.role === "tool" && row.result === null)) ? running : false;
</script>

<div class="flex flex-col">
  {#each rows as row, index (row.id)}
    <MessageItem
      message={row}
      prevRole={rows[index - 1]?.role ?? null}
      nextRole={rows[index + 1]?.role ?? null}
      running={(runningRow ?? lastRunning)(row, index === rows.length - 1)}
      nested
      labelMode={labelMode?.(row.role) ?? false}
      {onSharedLink}
      {onSharedMenu}
    />
  {/each}
</div>
