<script lang="ts">
  import { agentFailureText, type InstalledAgent } from "$lib/data/agentModels";
  import { useRefresh } from "$lib/data/refresh.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { createAgentsApi } from "$lib/services/agentsApi";
  import { backend } from "$lib/services/backend.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_STATE_CLASS } from "$lib/ui/CompactDialog.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import OutputPanel from "$lib/ui/OutputPanel.svelte";
  import RefreshButton from "$lib/ui/RefreshButton.svelte";

  interface Props {
    agent: InstalledAgent;
    onDismiss: () => void;
  }

  const { agent, onDismiss }: Props = $props();

  const api = createAgentsApi(() => backend.active);

  let lines = $state<string[]>([]);
  let loaded = $state(false);
  let failed = $state<string | null>(null);

  const load = async () => {
    const result = await api.log(agent.id);
    lines = result.ok ? result.value : [];
    failed = result.ok ? null : result.failure ? agentFailureText(result.failure) : t("CONNECTION_ERROR");
    loaded = true;
  };

  const refresh = useRefresh(load);
  const loading = $derived(!loaded || refresh.running);

  void load();
</script>

<CompactDialog title={t("AGENT_LOG")} subtitle={agent.name} {onDismiss}>
  {#snippet titleTrailing()}
    <RefreshButton {refresh} pullable={false} enabled={!loading} />
  {/snippet}
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CLOSE")}</Button>
  {/snippet}
  {#if !loading && lines.length}
    <OutputPanel text={lines.join("\n")} />
  {:else}
    <EmptyState {loading} text={failed ?? t("NO_LOGS")} class={DIALOG_STATE_CLASS} />
  {/if}
</CompactDialog>
