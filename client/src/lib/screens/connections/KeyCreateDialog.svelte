<script lang="ts">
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

  interface Props {
    gate: KeyGate;
    onDismiss: () => void;
  }

  const { gate, onDismiss }: Props = $props();

  const DEFAULT_NAME = "id_ed25519";

  const profile = backend.active;
  const api = createConnectionsApi(() => profile);

  let name = $state(DEFAULT_NAME);
  let failure = $state<string | null>(null);
  let saving = $state(false);

  const create = async () => {
    failure = null;
    saving = true;
    const result = await gate.run((key) => api.createKey(name.trim(), key));
    saving = false;
    if (result.ok) {
      connections.adopt(profile, result.value);
      paneSections.show("keys", true);
      onDismiss();
    } else if (!keyRefused(result)) failure = connectionFailureText(result.failure);
  };
</script>

<CompactDialog title={t("CREATE_SSH_KEY")} description={t("SSH_KEY_CREATE_DESCRIPTION")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void create()} enabled={!!name.trim() && !saving} needsServer>{t("CREATE")}</Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField value={name} oninput={(value) => (name = value)} label={t("NAME")} singleLine />
    {#if failure}
      <ErrorText text={failure} />
    {/if}
  </div>
</CompactDialog>
