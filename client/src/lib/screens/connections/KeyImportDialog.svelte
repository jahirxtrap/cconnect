<script lang="ts">
  import { untrack } from "svelte";
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import PathField from "$lib/ui/PathField.svelte";
  import { ConnectionChange } from "./connectionChange.svelte";

  interface Props {
    gate: KeyGate;
    onDismiss: () => void;
  }

  const { gate, onDismiss }: Props = $props();

  const KEY_LINES = 6;
  const MAX_KEY_BYTES = 64 * 1024;

  const change = new ConnectionChange(untrack(() => gate));

  let name = $state("");
  let pasted = $state("");
  let path = $state("");
  let passphrase = $state("");

  const ready = $derived(!!pasted.trim() || !!path.trim());

  const pick = (picked: string) => {
    path = picked;
    pasted = "";
  };

  const read = async (file: File) => {
    if (file.size > MAX_KEY_BYTES) {
      change.failure = t("SSH_KEY_REASON_NOT_KEY");
      return;
    }
    pasted = await file.text();
    path = "";
    if (!name.trim()) name = file.name;
  };

  const save = async () => {
    const fields = { name: name.trim(), private_key: pasted, path: pasted.trim() ? "" : path.trim(), passphrase };
    if (await change.save("keys", (api, key) => api.importKey(fields, key))) onDismiss();
  };
</script>

<CompactDialog title={t("IMPORT_SSH_KEY")} description={t("SSH_KEY_IMPORT_DESCRIPTION")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void save()} enabled={ready && !change.busy} needsServer>{t("IMPORT")}</Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField value={name} oninput={(value) => (name = value)} label={t("NAME")} optional singleLine />
    <InputField value={pasted} oninput={(value) => (pasted = value)} label={t("SSH_PRIVATE_KEY")} optional minLines={KEY_LINES} mono />
    <PathField
      value={path}
      onChange={(value) => (path = value)}
      onPick={pick}
      onUpload={(file) => void read(file)}
      label={t("SSH_KEY_FILE")}
      mode="file"
      optional
    />
    <InputField value={passphrase} oninput={(value) => (passphrase = value)} label={t("SSH_KEY_PASSPHRASE")} optional singleLine secret />
    {#if change.failure}
      <ErrorText text={change.failure} />
    {/if}
  </div>
</CompactDialog>
