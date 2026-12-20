<script lang="ts">
  import FileActionItems from "./FileActionItems.svelte";
  import type { MenuPoint } from "./menuSurface";
  import PopupMenu from "./PopupMenu.svelte";
  import SharedLinkActionsDialog from "./SharedLinkActionsDialog.svelte";
  import type { FileActionEntry } from "./sharedFileActions";

  interface Props {
    title: string;
    actions: FileActionEntry[];
    at: MenuPoint | null;
    onDismiss: () => void;
  }

  const { title, actions, at, onDismiss }: Props = $props();
</script>

{#if at}
  <PopupMenu open onOpenChange={(open) => !open && onDismiss()} anchor={at} label={title}>
    <FileActionItems {actions} />
  </PopupMenu>
{:else}
  <SharedLinkActionsDialog filename={title} {actions} {onDismiss} />
{/if}
