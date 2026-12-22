<script lang="ts">
  import { untrack } from "svelte";
  import { connectionFailureText, type ServerVpn } from "$lib/data/connectionModels";
  import { KeyGate, keyRefused } from "$lib/data/keyGate.svelte";
  import { paneSections } from "$lib/data/paneSections";
  import { transfers } from "$lib/data/transfers.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { connections } from "$lib/services/connections.svelte";
  import { createConnectionsApi } from "$lib/services/connectionsApi";
  import { sharedUploads, UPLOAD_DIR } from "$lib/services/uploadApi";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import PathPickerDialog from "$lib/ui/PathPickerDialog.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";

  interface Props {
    initial: ServerVpn | null;
    gate: KeyGate;
    onDismiss: () => void;
  }

  const { initial, gate, onDismiss }: Props = $props();

  const CONFIG_LINES = 6;
  const CONFIG_TYPES = ".conf,text/plain";
  const CONFIG_EXTENSION = /\.conf$/i;

  const start = untrack(() => initial);
  const profile = backend.active;
  const api = createConnectionsApi(() => profile);

  let name = $state(start?.name ?? "");
  let config = $state("");
  let claude = $state(start?.claude ?? true);
  let failure = $state<string | null>(null);
  let saving = $state(false);
  let browsing = $state(false);

  const ready = $derived(!!name.trim() && (!!start || !!config.trim()));

  const load = async (path: string) => {
    browsing = false;
    failure = null;
    const result = await gate.run((key) => api.vpnConfig(path, key));
    if (result.ok) {
      config = result.value;
      if (!name.trim()) name = (path.split(/[\\/]/).pop() ?? "").replace(CONFIG_EXTENSION, "");
    } else if (!keyRefused(result)) failure = connectionFailureText(result.failure);
  };

  const upload = async (file: File) => {
    browsing = false;
    const path = await transfers.upload(file, UPLOAD_DIR, "keep", sharedUploads(profile));
    if (path) void load(path);
    else failure = t("CONNECTION_ERROR");
  };

  const save = async () => {
    failure = null;
    saving = true;
    const fields = { name: name.trim(), config: config.trim() || null, claude };
    const result = await gate.run((key) => (start ? api.updateVpn(start.id, fields, key) : api.addVpn(fields, key)));
    saving = false;
    if (result.ok) {
      connections.adopt(profile, result.value);
      paneSections.show("vpns", true);
      onDismiss();
    } else if (!keyRefused(result)) failure = connectionFailureText(result.failure);
  };
</script>

<CompactDialog title={t(start ? "EDIT_VPN" : "ADD_VPN")} description={t("VPN_DESCRIPTION")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void save()} enabled={ready && !saving} needsServer>{t("SAVE")}</Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField value={name} oninput={(value) => (name = value)} label={t("NAME")} singleLine />
    <InputField
      value={config}
      oninput={(value) => (config = value)}
      label={t("WIREGUARD_CONFIG")}
      optional={!!start}
      minLines={CONFIG_LINES}
      mono
    />
    <ActionButton text={t("IMPORT_FROM_FILE")} onclick={() => (browsing = true)} class="w-full" />
    <SwitchRow title={t("ACCOUNT_DELEGATE")} summary={t("VPN_CLAUDE_SUMMARY")} checked={claude} onChange={(value) => (claude = value)} />
    {#if failure}
      <ErrorText text={failure} />
    {/if}
  </div>
</CompactDialog>

{#if browsing}
  <PathPickerDialog
    mode="file"
    accept={CONFIG_TYPES}
    onUpload={(file) => void upload(file)}
    onConfirm={(path) => void load(path)}
    onDismiss={() => (browsing = false)}
  />
{/if}
