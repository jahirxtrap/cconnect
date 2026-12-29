<script lang="ts">
  import FileUp from "@lucide/svelte/icons/file-up";
  import { untrack } from "svelte";
  import { deviceFailureText, type DevicesState, type DeviceSigning } from "$lib/data/deviceModels";
  import { GatedRequest } from "$lib/data/gatedRequest.svelte";
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import type { Profile } from "$lib/services/backend.svelte";
  import { devices } from "$lib/services/devices.svelte";
  import type { DeviceOutcome, DevicesApi } from "$lib/services/devicesApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";

  interface Props {
    gate: KeyGate;
    server: Profile;
    api: DevicesApi;
    signing: DeviceSigning | null;
    onDismiss: () => void;
  }

  const { gate, server, api, signing, onDismiss }: Props = $props();

  const KEY_ID_HINT = "2X9R4HXF34";
  const ISSUER_ID_HINT = "57246542-96fe-1a63-e053-0824d011072a";
  const KEY_TYPES = ".p8";
  const KEY_LINES = 4;

  let keyId = $state("");
  let issuerId = $state("");
  let privateKey = $state("");
  let picker = $state<HTMLInputElement | null>(null);

  const request = new GatedRequest(untrack(() => gate), untrack(() => server), deviceFailureText);
  const busy = $derived(request.busy);
  const complete = $derived(keyId.trim() !== "" && issuerId.trim() !== "" && privateKey.trim() !== "");

  const finish = async (action: (key: string) => Promise<DeviceOutcome<DevicesState>>) => {
    const result = await request.hold(action);
    if (!result.ok) return;
    devices.adopt(request.profile, result.value);
    onDismiss();
  };

  const save = () => {
    if (!complete || busy) return;
    void finish((key) => api.setSigning(keyId.trim(), issuerId.trim(), privateKey.trim(), key));
  };

  const pick = async () => {
    const file = picker?.files?.[0];
    if (picker) picker.value = "";
    if (file) privateKey = await file.text();
  };
</script>

{#snippet progress()}
  <LinearProgress />
{/snippet}

{#snippet keyFile()}
  <TooltipIconButton label={t("DEVICE_SIGNING_FILE")} onclick={() => picker?.click()}>
    <FileUp />
  </TooltipIconButton>
{/snippet}

<CompactDialog title={t("DEVICE_SIGNING")} description={t("DEVICE_SIGNING_DESCRIPTION")} header={busy ? progress : undefined} {onDismiss}>
  {#snippet buttons()}
    {#if signing}
      <Button onclick={() => void finish((key) => api.forgetSigning(key))} variant="danger" enabled={!busy}>{t("DELETE")}</Button>
    {/if}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={save} enabled={complete && !busy}>{t("SAVE")}</Button>
  {/snippet}
  <div class="flex flex-col gap-3">
    {#if request.failure}
      <ErrorText text={request.failure} />
    {/if}
    {#if signing}
      <p class="text-body-sm text-on-surface-variant">{t("DEVICE_SIGNING_CURRENT", signing.keyId)}</p>
    {/if}
    <InputField value={keyId} oninput={(value) => (keyId = value)} label={t("DEVICE_SIGNING_KEY_ID")} placeholder={KEY_ID_HINT} mono singleLine autofocus />
    <InputField value={issuerId} oninput={(value) => (issuerId = value)} label={t("DEVICE_SIGNING_ISSUER_ID")} placeholder={ISSUER_ID_HINT} mono singleLine />
    <InputField
      value={privateKey}
      oninput={(value) => (privateKey = value)}
      label={t("DEVICE_SIGNING_PRIVATE_KEY")}
      mono
      minLines={KEY_LINES}
      maxLines={KEY_LINES}
      trailing={keyFile}
    />
    <p class="text-body-sm text-on-surface-variant">{t("DEVICE_SIGNING_HINT")}</p>
  </div>
  <input bind:this={picker} type="file" accept={KEY_TYPES} onchange={() => void pick()} class="hidden" />
</CompactDialog>
