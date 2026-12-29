<script lang="ts">
  import { untrack } from "svelte";
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import { ConnectionChange } from "./connectionChange.svelte";

  interface Props {
    gate: KeyGate;
    onDismiss: () => void;
  }

  const { gate, onDismiss }: Props = $props();

  const DEFAULT_NAME = "id_ed25519";

  const change = new ConnectionChange(untrack(() => gate));

  let name = $state(DEFAULT_NAME);

  const create = async () => {
    if (await change.save("keys", (api, key) => api.createKey(name.trim(), key))) onDismiss();
  };
</script>

<CompactDialog title={t("CREATE_SSH_KEY")} description={t("SSH_KEY_CREATE_DESCRIPTION")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void create()} enabled={!!name.trim() && !change.busy} needsServer>{t("CREATE")}</Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField value={name} oninput={(value) => (name = value)} label={t("NAME")} singleLine />
    {#if change.failure}
      <ErrorText text={change.failure} />
    {/if}
  </div>
</CompactDialog>
