<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { serverPorts } from "$lib/services/serverPorts.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";

  interface Props {
    onDismiss: () => void;
  }

  const { onDismiss }: Props = $props();

  const MAX_PORT = 65535;

  let server = $state("");
  let local = $state("");
  let failure = $state<string | null>(null);
  let opening = $state(false);

  const portOf = (value: string) => {
    const number = Number.parseInt(value, 10);
    return number > 0 && number <= MAX_PORT ? number : null;
  };

  const open = async () => {
    const target = portOf(server);
    if (target === null) return;
    failure = null;
    opening = true;
    try {
      await serverPorts.open(backend.active, target, portOf(local) ?? target);
      onDismiss();
    } catch (error) {
      failure = String(error);
    } finally {
      opening = false;
    }
  };
</script>

<CompactDialog title={t("OPEN_SERVER_PORT")} description={t("OPEN_SERVER_PORT_DESCRIPTION")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void open()} enabled={portOf(server) !== null && !opening}>{t("OPEN")}</Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField value={server} oninput={(value) => (server = value.replace(/\D/g, ""))} label={t("SERVER_PORT")} singleLine />
    <InputField
      value={local}
      oninput={(value) => (local = value.replace(/\D/g, ""))}
      label={t("DEVICE_PORT")}
      placeholder={server}
      optional
      singleLine
    />
    {#if failure}
      <ErrorText text={failure} />
    {/if}
  </div>
</CompactDialog>
