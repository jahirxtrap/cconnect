<script lang="ts">
  import { onDestroy } from "svelte";
  import { connectionFailureText, portOf, toolMissing, type ConnectionsState, type ServerTool } from "$lib/data/connectionModels";
  import { formatSize } from "$lib/data/format";
  import { KeyGate, keyRefused } from "$lib/data/keyGate.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { connections } from "$lib/services/connections.svelte";
  import { createConnectionsApi, type ConnectionOutcome } from "$lib/services/connectionsApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";

  interface Props {
    tool: ServerTool;
    gate: KeyGate;
    onDismiss: () => void;
  }

  const { tool, gate, onDismiss }: Props = $props();

  const profile = backend.active;
  const api = createConnectionsApi(() => profile);

  let server = $state("");
  let failure = $state<string | null>(null);
  let opening = $state(false);
  let dismissed = false;

  onDestroy(() => (dismissed = true));

  const port = $derived(portOf(server));
  const lacking = $derived(toolMissing(tool));
  const busy = $derived(opening || tool.installing);

  const run = async (action: (key: string) => Promise<ConnectionOutcome<ConnectionsState>>): Promise<boolean> => {
    const result = await gate.run(action);
    if (result.ok) connections.adopt(profile, result.value);
    else if (!keyRefused(result)) failure = connectionFailureText(result.failure);
    return result.ok;
  };

  const open = async () => {
    const target = port;
    if (target === null) return;
    failure = null;
    opening = true;
    const ready = !lacking || (await run((key) => api.installTunnelTools(key)));
    const opened = ready && !dismissed && (await run((key) => api.openPublicTunnel(target, key)));
    opening = false;
    if (opened) onDismiss();
  };
</script>

{#snippet progress()}
  <LinearProgress />
{/snippet}

<CompactDialog
  title={t("OPEN_PUBLIC_TUNNEL")}
  description={t("OPEN_PUBLIC_TUNNEL_DESCRIPTION")}
  header={busy ? progress : undefined}
  {onDismiss}
>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void open()} enabled={port !== null && !busy} needsServer>
      {t(lacking ? "TUNNEL_DOWNLOAD_OPEN" : "OPEN")}
    </Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField value={server} oninput={(value) => (server = value)} label={t("SERVER_PORT")} singleLine integer />
    {#if lacking}
      <p class="text-body-sm text-on-surface-variant">
        {t("SERVER_DOWNLOAD_NOTE", `${tool.name} (${formatSize(tool.download)})`)}
      </p>
    {/if}
    {#if failure}
      <ErrorText text={failure} />
    {/if}
  </div>
</CompactDialog>
