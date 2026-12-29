<script lang="ts">
  import { untrack } from "svelte";
  import type { ConnectionsState, ServerSshHost, SshAuth } from "$lib/data/connectionModels";
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import { DEFAULT_SSH_PORT } from "$lib/data/sshStore.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import HostPortFields from "$lib/ui/HostPortFields.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";
  import { ConnectionChange } from "./connectionChange.svelte";

  interface Props {
    initial: ServerSshHost | null;
    preset?: { name: string; host: string } | null;
    snapshot: ConnectionsState;
    gate: KeyGate;
    onDismiss: () => void;
  }

  const { initial, preset = null, snapshot, gate, onDismiss }: Props = $props();

  const NONE = "";

  const start = untrack(() => initial);
  const change = new ConnectionChange(untrack(() => gate));

  let name = $state(start?.name ?? untrack(() => preset?.name) ?? "");
  let host = $state(start?.host ?? untrack(() => preset?.host) ?? "");
  let port = $state(String(start?.port ?? DEFAULT_SSH_PORT));
  let user = $state(start?.user ?? "");
  let password = $state("");
  let auth = $state<SshAuth>(start?.auth ?? "password");
  let keyId = $state(start?.keyId ?? untrack(() => snapshot.keys[0]?.id) ?? NONE);
  let vpnId = $state(start?.vpnId ?? NONE);
  let claude = $state(start?.claude ?? true);

  const keys = $derived(snapshot.keys);
  const vpns = $derived(snapshot.vpns);
  const byKey = $derived(auth === "key");
  const methods = $derived([
    { value: "password", label: t("SSH_PASSWORD") },
    ...(keys.length ? [{ value: "key", label: t("SSH_KEY") }] : []),
  ]);
  const passwordKept = $derived(!password && start?.auth === "password");
  const ready = $derived(!!host.trim() && !!user.trim() && (byKey ? !!keyId : !!password || passwordKept));

  const save = async () => {
    const fields = {
      id: start?.id ?? null,
      name: name.trim(),
      host: host.trim(),
      port: Number.parseInt(port, 10) || DEFAULT_SSH_PORT,
      user: user.trim(),
      password: byKey ? null : password || null,
      keyId: byKey ? keyId : null,
      vpnId: vpnId || null,
      claude,
    };
    if (await change.save("hosts", (api, key) => api.saveHost(fields, key))) onDismiss();
  };
</script>

<CompactDialog title={t(start ? "EDIT_SSH_HOST" : "ADD_SSH_HOST")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void save()} enabled={ready && !change.busy} needsServer>{t("SAVE")}</Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField value={name} oninput={(value) => (name = value)} label={t("SSH_NAME")} optional singleLine />
    <HostPortFields {host} {port} onHost={(value) => (host = value)} onPort={(value) => (port = value)} />
    <InputField value={user} oninput={(value) => (user = value)} label={t("SSH_USER")} singleLine />
    {#if methods.length > 1}
      <SelectField label={t("ENVIRONMENT_AUTH")} selected={auth} options={methods} onSelect={(value) => (auth = value as SshAuth)} />
    {/if}
    {#if byKey}
      <SelectField
        label={t("SSH_KEY")}
        selected={keyId}
        options={keys.map((item) => ({ value: item.id, label: item.name }))}
        onSelect={(value) => (keyId = value)}
      />
    {:else}
      <InputField
        value={password}
        oninput={(value) => (password = value)}
        label={t("SSH_PASSWORD")}
        optional={passwordKept}
        singleLine
        secret
      />
    {/if}
    {#if vpns.length}
      <SelectField
        label={t("VPN")}
        selected={vpnId}
        options={[{ value: NONE, label: t("AUTH_NONE") }, ...vpns.map((item) => ({ value: item.id, label: item.name }))]}
        onSelect={(value) => (vpnId = value)}
      />
    {/if}
    <SwitchRow title={t("SSH_HOST_CLAUDE")} summary={t("SSH_HOST_CLAUDE_SUMMARY")} checked={claude} onChange={(value) => (claude = value)} />
    {#if change.failure}
      <ErrorText text={change.failure} />
    {/if}
  </div>
</CompactDialog>
