<script lang="ts">
  import Globe from "@lucide/svelte/icons/globe";
  import { untrack } from "svelte";
  import { connectionFailureText, portOf, toolMissing, type ConnectionsState, type ServerTool } from "$lib/data/connectionModels";
  import { KeyGate, keyRefused } from "$lib/data/keyGate.svelte";
  import { paneSections } from "$lib/data/paneSections";
  import { t } from "$lib/i18n/index.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { connections } from "$lib/services/connections.svelte";
  import { createConnectionsApi, type ConnectionOutcome } from "$lib/services/connectionsApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import ToolRow from "./ToolRow.svelte";

  interface Props {
    initial: number | null;
    tool: ServerTool;
    gate: KeyGate;
    onDismiss: () => void;
  }

  const { initial, tool, gate, onDismiss }: Props = $props();

  const profile = backend.active;
  const api = createConnectionsApi(() => profile);

  let server = $state(untrack(() => initial?.toString() ?? ""));
  let failure = $state<string | null>(null);
  let opening = $state(false);

  const port = $derived(portOf(server));
  const lacking = $derived(toolMissing(tool));
  const busy = $derived(opening || tool.installing);

  const run = async (action: (key: string) => Promise<ConnectionOutcome<ConnectionsState>>): Promise<boolean> => {
    failure = null;
    const result = await gate.run(action);
    if (result.ok) connections.adopt(profile, result.value);
    else if (!keyRefused(result)) failure = connectionFailureText(result.failure);
    return result.ok;
  };

  const open = async () => {
    const target = port;
    if (target === null) return;
    opening = true;
    const opened = await run((key) => api.openPublicTunnel(target, key));
    opening = false;
    if (!opened) return;
    paneSections.show("tunnels", true);
    onDismiss();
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
    <Button onclick={() => void open()} enabled={port !== null && !lacking && !busy} needsServer>{t("OPEN")}</Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField value={server} oninput={(value) => (server = value)} label={t("SERVER_PORT")} singleLine integer />
    {#if lacking}
      <ToolRow icon={Globe} title={t("TUNNEL_TOOLS_MISSING")} {tool} onInstall={() => void run((key) => api.installTunnelTools(key))} />
    {/if}
    {#if failure}
      <ErrorText text={failure} />
    {/if}
  </div>
</CompactDialog>
