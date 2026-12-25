<script lang="ts">
  import { untrack } from "svelte";
  import { stemOf } from "$lib/data/archives";
  import { t } from "$lib/i18n/index.svelte";
  import type { SharedEntry } from "$lib/services/sharedApi";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import RenameDialog from "$lib/ui/RenameDialog.svelte";

  interface Props {
    entry: SharedEntry;
    siblings: SharedEntry[];
    onConfirm: (name: string) => void;
    onDismiss: () => void;
  }

  const { entry, siblings, onConfirm, onDismiss }: Props = $props();

  let typed = $state(untrack(() => entry.name));
  let asking = $state(false);

  const stem = (name: string) => (entry.isDir ? name : stemOf(name));
  const extension = (name: string) => name.slice(stem(name).length).toLowerCase();

  const save = (name: string) => {
    typed = name;
    const had = extension(entry.name);
    if (had && extension(name) !== had) asking = true;
    else onConfirm(name);
  };

  const taken = (name: string) => siblings.some((item) => item.file !== entry.file && item.name.toLowerCase() === name.toLowerCase());
</script>

{#if asking}
  <ConfirmDialog
    title={t("RENAME")}
    text={t("CHANGE_EXTENSION_CONFIRM", entry.name)}
    confirmLabel={t("RENAME")}
    onConfirm={() => onConfirm(typed)}
    onDismiss={() => (asking = false)}
  />
{:else}
  <RenameDialog
    initial={typed}
    selected={stem(typed)}
    errorOf={(input) => (taken(input.trim()) ? t("ALREADY_EXISTS") : null)}
    onConfirm={(input) => save(input.trim())}
    {onDismiss}
  />
{/if}
