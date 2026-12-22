<script lang="ts">
  import Folder from "@lucide/svelte/icons/folder";
  import { connectionFailureText } from "$lib/data/connectionModels";
  import { KeyGate, keyRefused } from "$lib/data/keyGate.svelte";
  import { paneSections } from "$lib/data/paneSections";
  import { t } from "$lib/i18n/index.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { connections } from "$lib/services/connections.svelte";
  import { createConnectionsApi } from "$lib/services/connectionsApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import PathPickerDialog from "$lib/ui/PathPickerDialog.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";

  interface Props {
    gate: KeyGate;
    onDismiss: () => void;
  }

  const { gate, onDismiss }: Props = $props();

  const KEY_LINES = 6;
  const MAX_KEY_BYTES = 64 * 1024;

  const profile = backend.active;
  const api = createConnectionsApi(() => profile);

  let name = $state("");
  let pasted = $state("");
  let path = $state("");
  let passphrase = $state("");
  let failure = $state<string | null>(null);
  let saving = $state(false);
  let browsing = $state(false);

  const ready = $derived(!!pasted.trim() || !!path.trim());

  const pick = (picked: string) => {
    browsing = false;
    path = picked;
    pasted = "";
  };

  const read = async (file: File) => {
    browsing = false;
    if (file.size > MAX_KEY_BYTES) {
      failure = t("SSH_KEY_REASON_NOT_KEY");
      return;
    }
    pasted = await file.text();
    path = "";
    if (!name.trim()) name = file.name;
  };

  const save = async () => {
    failure = null;
    saving = true;
    const fields = { name: name.trim(), private_key: pasted, path: pasted.trim() ? "" : path.trim(), passphrase };
    const result = await gate.run((key) => api.importKey(fields, key));
    saving = false;
    if (result.ok) {
      connections.adopt(profile, result.value);
      paneSections.show("keys", true);
      onDismiss();
    } else if (!keyRefused(result)) failure = connectionFailureText(result.failure);
  };
</script>

{#snippet browse()}
  <TooltipIconButton label={t("BROWSE")} onclick={() => (browsing = true)}>
    <Folder />
  </TooltipIconButton>
{/snippet}

<CompactDialog title={t("IMPORT_SSH_KEY")} description={t("SSH_KEY_IMPORT_DESCRIPTION")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void save()} enabled={ready && !saving} needsServer>{t("IMPORT")}</Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField value={name} oninput={(value) => (name = value)} label={t("NAME")} optional singleLine />
    <InputField value={pasted} oninput={(value) => (pasted = value)} label={t("SSH_PRIVATE_KEY")} optional minLines={KEY_LINES} mono />
    <InputField value={path} oninput={(value) => (path = value)} label={t("SSH_KEY_FILE")} optional singleLine url trailing={browse} />
    <InputField value={passphrase} oninput={(value) => (passphrase = value)} label={t("SSH_KEY_PASSPHRASE")} optional singleLine secret />
    {#if failure}
      <ErrorText text={failure} />
    {/if}
  </div>
</CompactDialog>

{#if browsing}
  <PathPickerDialog mode="file" start={path} onUpload={(file) => void read(file)} onConfirm={pick} onDismiss={() => (browsing = false)} />
{/if}
