<script lang="ts">
  import { untrack } from "svelte";
  import { DEFAULT_SSH_PORT, type SshProfile } from "$lib/data/sshStore.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import HostPortFields from "$lib/ui/HostPortFields.svelte";
  import InputField from "$lib/ui/InputField.svelte";

  interface Props {
    initial: SshProfile | null;
    onConfirm: (profile: SshProfile) => void;
    onDismiss: () => void;
  }

  const { initial, onConfirm, onDismiss }: Props = $props();

  const start = untrack(() => initial);

  let name = $state(start?.name ?? "");
  let host = $state(start?.host ?? "");
  let port = $state(String(start?.port ?? DEFAULT_SSH_PORT));
  let user = $state(start?.user ?? "");
  let password = $state(start?.password ?? "");

  const save = () => {
    onConfirm({
      id: start?.id ?? crypto.randomUUID(),
      name: name.trim() || host.trim(),
      host: host.trim(),
      port: Number.parseInt(port.trim(), 10) || DEFAULT_SSH_PORT,
      user: user.trim(),
      password,
      os: start?.os ?? null,
    });
  };
</script>

<CompactDialog title={t(start ? "EDIT_SSH_HOST" : "ADD_SSH_HOST")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={save} enabled={!!host.trim() && !!user.trim()}>{t("SAVE")}</Button>
  {/snippet}
  <div class="flex flex-col gap-2">
    <InputField value={name} oninput={(value) => (name = value)} label={t("SSH_NAME")} optional singleLine />
    <HostPortFields {host} {port} onHost={(value) => (host = value)} onPort={(value) => (port = value)} />
    <InputField value={user} oninput={(value) => (user = value)} label={t("SSH_USER")} singleLine />
    <InputField
      value={password}
      oninput={(value) => (password = value)}
      label={t("SSH_PASSWORD")}
      optional
      singleLine
      secret
    />
  </div>
</CompactDialog>
