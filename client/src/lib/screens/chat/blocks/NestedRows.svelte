<script lang="ts">
  import type { ChatMessage, Role } from "$lib/data/chatModels";
  import MessageItem from "./MessageItem.svelte";

  interface Props {
    rows: ChatMessage[];
    running: boolean;
    labelMode?: ((role: Role) => boolean) | null;
    onSharedLink?: (url: string, filename: string) => void;
  }

  const { rows, running, labelMode = null, onSharedLink }: Props = $props();
</script>

<div class="flex flex-col">
  {#each rows as row, index (row.id)}
    <MessageItem
      message={row}
      prevRole={rows[index - 1]?.role ?? null}
      nextRole={rows[index + 1]?.role ?? null}
      running={running && index === rows.length - 1 && (row.role === "thinking" || (row.role === "tool" && row.result === null))}
      nested
      labelMode={labelMode?.(row.role) ?? false}
      {onSharedLink}
    />
  {/each}
</div>
