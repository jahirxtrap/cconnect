<script lang="ts">
  import { sessionTitle } from "$lib/data/agentModels";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import RenameDialog from "$lib/ui/RenameDialog.svelte";
  import type { AgentSessionList } from "./agentSessions.svelte";

  interface Props {
    list: AgentSessionList;
  }

  const { list }: Props = $props();
</script>

{#if list.renaming}
  {const target = $derived(list.renaming)}
  <RenameDialog
    initial={target.title ?? ""}
    onConfirm={(title) => void list.rename(target, title)}
    onDismiss={() => (list.renaming = null)}
  />
{/if}

{#if list.deleting}
  {const target = $derived(list.deleting)}
  <ConfirmDialog
    title={t("DELETE")}
    text={t("DELETE_CONVERSATION_CONFIRM", sessionTitle(target))}
    confirmLabel={t("DELETE")}
    danger
    onConfirm={() => void list.remove(target)}
    onDismiss={() => (list.deleting = null)}
  />
{/if}

{#if list.categorizing}
  {const target = $derived(list.categorizing)}
  <RenameDialog
    initial=""
    title={t("ADD_CATEGORY")}
    confirmLabel={t("CREATE")}
    onConfirm={(name) => void list.createCategoryWith(name, target)}
    onDismiss={() => (list.categorizing = null)}
  />
{/if}

{#if list.forking}
  {const target = $derived(list.forking)}
  <ConfirmDialog
    title={t("CHAT_FORK")}
    text={t("FORK_CONFIRM_ALL", sessionTitle(target))}
    confirmLabel={t("CHAT_FORK")}
    onConfirm={() => void list.fork(target)}
    onDismiss={() => (list.forking = null)}
  />
{/if}

{#if list.failure}
  {const message = $derived(list.failure)}
  <CompactDialog title={t("CONNECTION_ERROR")} onDismiss={() => (list.failure = null)}>
    {#snippet buttons()}
      <Button onclick={() => (list.failure = null)}>{t("ACCEPT")}</Button>
    {/snippet}
    <p class="text-body-sm text-on-surface-variant">{message}</p>
  </CompactDialog>
{/if}
