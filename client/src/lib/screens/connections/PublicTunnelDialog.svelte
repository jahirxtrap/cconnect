<script lang="ts">
  import Globe from "@lucide/svelte/icons/globe";
  import { untrack } from "svelte";
  import { portOf, toolMissing, type ServerTool } from "$lib/data/connectionModels";
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import { ConnectionChange } from "./connectionChange.svelte";
  import ToolRow from "./ToolRow.svelte";

  interface Props {
    initial: number | null;
    tool: ServerTool;
    gate: KeyGate;
    onDismiss: () => void;
  }

  const { initial, tool, gate, onDismiss }: Props = $props();

  const change = new ConnectionChange(untrack(() => gate));

  let server = $state(untrack(() => initial?.toString() ?? ""));

  const port = $derived(portOf(server));
  const lacking = $derived(toolMissing(tool));
  const busy = $derived(change.busy || tool.installing);

  const open = async () => {
    const target = port;
    if (target === null) return;
    if (await change.save("tunnels", (api, key) => api.openPublicTunnel(target, key))) onDismiss();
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
      <ToolRow icon={Globe} title={t("TUNNEL_TOOLS_MISSING")} {tool} onInstall={() => void change.change((api, key) => api.installTunnelTools(key))} />
    {/if}
    {#if change.failure}
      <ErrorText text={change.failure} />
    {/if}
  </div>
</CompactDialog>
