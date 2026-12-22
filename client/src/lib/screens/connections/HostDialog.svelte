<script lang="ts">
  import { untrack } from "svelte";
  import {
    connectionFailureText,
    DEFAULT_SSH_PORT,
    type ConnectionsState,
    type ServerSshHost,
    type SshAuth,
  } from "$lib/data/connectionModels";
  import { KeyGate, keyRefused } from "$lib/data/keyGate.svelte";
  import { paneSections } from "$lib/data/paneSections";
  import { t } from "$lib/i18n/index.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { connections } from "$lib/services/connections.svelte";
  import { createConnectionsApi } from "$lib/services/connectionsApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import { FIELD_PORT_CLASS, FIELD_ROW_CLASS, FIELD_WIDE_CLASS } from "$lib/ui/field";
  import InputField from "$lib/ui/InputField.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";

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
  const profile = backend.active;
  const api = createConnectionsApi(() => profile);

  let name = $state(start?.name ?? untrack(() => preset?.name) ?? "");
  let host = $state(start?.host ?? untrack(() => preset?.host) ?? "");
  let port = $state(String(start?.port ?? DEFAULT_SSH_PORT));
  let user = $state(start?.user ?? "");
  let password = $state("");
  let auth = $state<SshAuth>(start?.auth ?? "password");
  let keyId = $state(start?.keyId ?? untrack(() => snapshot.keys[0]?.id) ?? NONE);
  let vpnId = $state(start?.vpnId ?? NONE);
  let claude = $state(start?.claude ?? true);
  let failure = $state<string | null>(null);
  let saving = $state(false);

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
    failure = null;
    saving = true;
    const result = await gate.run((key) =>
      api.saveHost(
        {
          id: start?.id ?? null,
          name: name.trim(),
          host: host.trim(),
          port: Number.parseInt(port, 10) || DEFAULT_SSH_PORT,
          user: user.trim(),
          password: byKey ? null : password || null,
          keyId: byKey ? keyId : null,
          vpnId: vpnId || null,
          claude,
          trust: false,
        },
        key,
      ),
    );
    saving = false;
    if (result.ok) {
      connections.adopt(profile, result.value);
      paneSections.show("hosts", true);
      onDismiss();
    } else if (!keyRefused(result)) failure = connectionFailureText(result.failure);
  };
</script>

<CompactDialog title={t(start ? "EDIT_SSH_HOST" : "ADD_SSH_HOST")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void save()} enabled={ready && !saving} needsServer>{t("SAVE")}</Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField value={name} oninput={(value) => (name = value)} label={t("SSH_NAME")} optional singleLine />
    <div class={FIELD_ROW_CLASS}>
      <InputField value={host} oninput={(value) => (host = value)} label={t("HOST")} singleLine class={FIELD_WIDE_CLASS} />
      <InputField
        value={port}
        oninput={(value) => (port = value)}
        integer
        label={t("PORT")}
        singleLine
        class={FIELD_PORT_CLASS}
      />
    </div>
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
    {#if failure}
      <ErrorText text={failure} />
    {/if}
  </div>
</CompactDialog>
