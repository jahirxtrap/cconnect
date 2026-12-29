<script lang="ts">
  import { untrack } from "svelte";
  import type { ServerVpn } from "$lib/data/connectionModels";
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import { transfers } from "$lib/data/transfers.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { sharedUploads, UPLOAD_DIR } from "$lib/services/uploadApi";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import PathPickerDialog from "$lib/ui/PathPickerDialog.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";
  import { ConnectionChange } from "./connectionChange.svelte";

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
  const change = new ConnectionChange(untrack(() => gate));

  let name = $state(start?.name ?? "");
  let config = $state("");
  let claude = $state(start?.claude ?? true);
  let browsing = $state(false);

  const ready = $derived(!!name.trim() && (!!start || !!config.trim()));

  const load = async (path: string) => {
    browsing = false;
    const read = await change.ask((key) => change.api.vpnConfig(path, key));
    if (!read.ok) return;
    config = read.value;
    if (!name.trim()) name = (path.split(/[\\/]/).pop() ?? "").replace(CONFIG_EXTENSION, "");
  };

  const upload = async (file: File) => {
    browsing = false;
    const path = await transfers.upload(file, UPLOAD_DIR, "keep", sharedUploads(change.profile));
    if (path) void load(path);
    else change.failure = t("CONNECTION_ERROR");
  };

  const save = async () => {
    const fields = { name: name.trim(), config: config.trim() || null, claude };
    const saved = await change.save("vpns", (api, key) =>
      start ? api.updateVpn(start.id, fields, key) : api.addVpn(fields, key),
    );
    if (saved) onDismiss();
  };
</script>

<CompactDialog title={t(start ? "EDIT_VPN" : "ADD_VPN")} description={t("VPN_DESCRIPTION")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void save()} enabled={ready && !change.busy} needsServer>{t("SAVE")}</Button>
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
    {#if change.failure}
      <ErrorText text={change.failure} />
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
