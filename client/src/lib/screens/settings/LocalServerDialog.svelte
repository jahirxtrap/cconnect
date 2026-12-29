<script lang="ts">
  import { emptyAuth, type AuthInput } from "$lib/data/auth";
  import { settings } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import QrCode from "@lucide/svelte/icons/qr-code";
  import PathField from "$lib/ui/PathField.svelte";
  import { localServer, RUN_MODE_LABELS } from "$lib/services/localServer.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import OutputPanel from "$lib/ui/OutputPanel.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import EnvironmentQrDialog from "./EnvironmentQrDialog.svelte";

  interface Props {
    onDismiss: () => void;
  }

  const { onDismiss }: Props = $props();

  let source = $state(settings.localServerSource);
  let commandPath = $state(settings.localServerCommandPath);
  let dir = $state(settings.localServerDir);
  let python = $state(settings.localServerPython);
  let pythonPath = $state(settings.localServerPythonPath);
  let mode = $state(settings.localServerMode);
  let publicHost = $state(settings.localServerPublicHost);

  const SOURCE_OPTIONS = [
    { value: "native", label: t("LOCAL_SERVER_NATIVE") },
    { value: "python", label: t("LOCAL_SERVER_REPOSITORY") },
  ];

  const PYTHON_OPTIONS = [
    { value: "auto", label: t("PYTHON_AUTO") },
    { value: "system", label: t("PYTHON_SYSTEM") },
    { value: "custom", label: t("PYTHON_CUSTOM") },
  ];

  const MODE_OPTIONS = Object.entries(RUN_MODE_LABELS).map(([value, label]) => ({ value, label: t(label) }));

  const info = $derived(localServer.info);

  const failure = $derived.by(() => {
    if (info.error === "bad_dir") return t("LOCAL_SERVER_BAD_DIR");
    if (info.error === "no_python") return t("LOCAL_SERVER_NO_PYTHON");
    if (info.error === "no_command") return t("LOCAL_SERVER_NO_COMMAND");
    if (info.error === "launch_failed") return t("LOCAL_SERVER_LAUNCH_FAILED");
    if (info.error === "port_busy") return t("LOCAL_SERVER_PORT_BUSY", info.port);
    if (info.error === "mode_mismatch") return t("LOCAL_SERVER_MODE_MISMATCH");
    if (info.error === "crashed") return info.errorDetail ?? t("LOCAL_SERVER_STOPPED");
    return null;
  });

  const panel = $derived.by(() => {
    const lines = [t("LABELED_VALUE", t("LOCAL_URL"), `http://localhost:${info.port}`)];
    if (info.publicUrl) lines.push(t("LABELED_VALUE", t("PUBLIC_URL"), info.publicUrl));
    if (info.token) lines.push(t("LABELED_VALUE", t("TOKEN"), info.token));
    if (info.securityKey) lines.push(t("LABELED_VALUE", t("SECURITY_KEY"), info.securityKey));
    return lines.join("\n");
  });

  const auth = $derived<AuthInput>({ ...emptyAuth(), kind: info.token ? "bearer" : "none", token: info.token ?? "" });

  let showingCodes = $state(false);

  const save = () => {
    settings.localServerSource = source;
    settings.localServerCommandPath = commandPath.trim();
    settings.localServerDir = dir.trim();
    settings.localServerPython = python;
    settings.localServerPythonPath = pythonPath.trim();
    settings.localServerMode = mode;
    settings.localServerPublicHost = publicHost.trim();
    onDismiss();
  };
</script>

<CompactDialog title={t("LOCAL_SERVER")} {onDismiss}>
  {#snippet titleTrailing()}
    {#if info.publicUrl}
      <TooltipIconButton label={t("SHOW_QR")} onclick={() => (showingCodes = true)}>
        <QrCode />
      </TooltipIconButton>
    {/if}
  {/snippet}
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={save}>{t("SAVE")}</Button>
  {/snippet}
  <div class="flex flex-col gap-2">
    <SelectField
      label={t("LOCAL_SERVER_SOURCE")}
      selected={source}
      options={SOURCE_OPTIONS}
      onSelect={(value) => (source = value)}
    />

    {#if source === "native"}
      <PathField
        value={commandPath}
        onChange={(value) => (commandPath = value)}
        label={t("COMMAND_PATH")}
        placeholder={t("COMMAND_PATH_AUTO")}
        mode="file"
        onThisMachine
      />
    {:else}
      <PathField value={dir} onChange={(value) => (dir = value)} label={t("LOCAL_SERVER_FOLDER")} onThisMachine />

      <SelectField
        label={t("PYTHON")}
        selected={python}
        options={PYTHON_OPTIONS}
        onSelect={(value) => (python = value)}
      />

      {#if python === "custom"}
        <PathField
          value={pythonPath}
          onChange={(value) => (pythonPath = value)}
          label={t("PYTHON_PATH")}
          mode="file"
          onThisMachine
        />
      {/if}
    {/if}

    <SelectField label={t("RUN_MODE")} selected={mode} options={MODE_OPTIONS} onSelect={(value) => (mode = value)} />

    {#if mode === "caddy"}
      <InputField
        value={publicHost}
        oninput={(value) => (publicHost = value)}
        label={t("PUBLIC_HOST")}
        singleLine
      />
    {/if}

    {#if failure}
      <ErrorText text={failure} class="mt-1" />
    {:else}
      <OutputPanel text={panel} class="mt-1" />
    {/if}
  </div>
</CompactDialog>

{#if showingCodes && info.publicUrl}
  <EnvironmentQrDialog
    title={t("LOCAL_SERVER")}
    url={info.publicUrl}
    name=""
    {auth}
    securityKey={info.securityKey ?? ""}
    onDismiss={() => (showingCodes = false)}
  />
{/if}
