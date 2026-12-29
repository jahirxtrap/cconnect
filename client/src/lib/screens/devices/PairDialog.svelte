<script lang="ts">
  import { untrack } from "svelte";
  import { deviceFailureText, type DeviceFailure, type DevicesState, type PairingState, type SavedDevice } from "$lib/data/deviceModels";
  import { GatedRequest } from "$lib/data/gatedRequest.svelte";
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import { securityKeys } from "$lib/data/securityKeys.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import type { Profile } from "$lib/services/backend.svelte";
  import { devices } from "$lib/services/devices.svelte";
  import type { DeviceOutcome, DevicesApi } from "$lib/services/devicesApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import QrCode, { QR_HINT_CLASS } from "$lib/ui/QrCode.svelte";
  import SegmentedButtons from "$lib/ui/SegmentedButtons.svelte";

  interface Props {
    gate: KeyGate;
    server: Profile;
    api: DevicesApi;
    pairing: PairingState | null;
    saved?: SavedDevice | null;
    failure?: DeviceFailure | null;
    onDismiss: () => void;
  }

  const { gate, server, api, pairing, saved = null, failure = null, onDismiss }: Props = $props();

  const QR = 0;
  const CODE = 1;
  const ADDRESS = 2;
  const DESCRIPTIONS = ["DEVICE_PAIR_DESCRIPTION", "DEVICE_PAIR_CODE_DESCRIPTION", "DEVICE_CONNECT_DESCRIPTION"];
  const ADDRESS_HINT = "192.168.1.20:37251";
  const CODE_HINT = "123456";
  const PORT_SUFFIX = /:\d+$/;

  const reasonOf = (found: DeviceFailure | null) =>
    saved && found?.reason === "other" ? t("DEVICE_ANSWERED_OTHER", found.detail, saved.name) : deviceFailureText(found);

  let selected = $state(untrack(() => (saved ? ADDRESS : QR)));
  let qrText = $state<string | null>(null);
  let offered = $state<string | null>(null);
  let address = $state(untrack(() => saved?.address ?? ""));
  let code = $state("");
  let paired = $state<string | null>(null);

  const request = new GatedRequest(untrack(() => gate), untrack(() => server), reasonOf);
  const { profile } = request;
  request.failure = untrack(() => failure && reasonOf(failure));
  const busy = $derived(request.busy);
  const failed = $derived(request.failure);

  const typedFrom = untrack(() => (saved?.platform === "android" && saved.address ? saved.address.search(PORT_SUFFIX) + 1 : !!saved));
  const options = $derived([t("QR_CODE"), t("DEVICE_PAIR_CODE"), t("DEVICE_CONNECT_ADDRESS")]);
  const waiting = $derived(busy || (selected === QR && pairing?.status === "pairing"));
  const complete = $derived(selected === ADDRESS ? address.trim() !== "" : address.trim() !== "" && code.trim() !== "");
  const snapshot = $derived(devices.stateOf(profile));
  const landed = $derived(
    saved
      ? !!snapshot?.saved.find((entry) => entry.id === saved.id)?.connected
      : paired !== null && !!snapshot?.devices.some((device) => device.address?.startsWith(`${paired}:`)),
  );

  $effect(() => {
    if (selected !== QR || qrText || offered !== null) return;
    offered = "";
    void untrack(() => request.ask((key) => api.startPairing(key))).then((result) => {
      if (!result.ok) return;
      qrText = result.value.text;
      offered = result.value.name;
    });
  });

  $effect(() => {
    if (!offered || pairing?.name !== offered) return;
    if (pairing.status === "paired") land(pairing.address);
    else if (pairing.status === "failed") request.failure = deviceFailureText({ reason: "pair", detail: pairing.detail });
  });

  $effect(() => {
    if (landed) onDismiss();
  });

  $effect(() => () => {
    if (offered) void api.stopPairing(securityKeys.keyFor(profile));
  });

  const land = (at: string) => {
    paired = at.replace(PORT_SUFFIX, "");
    address = paired;
    code = "";
    selected = ADDRESS;
  };

  const finish = async (action: (key: string) => Promise<DeviceOutcome<DevicesState>>, done: () => void) => {
    const result = await request.hold(action);
    if (!result.ok) return;
    devices.adopt(profile, result.value);
    done();
  };

  const submit = () => {
    if (!complete || waiting) return;
    const at = address.trim();
    if (selected === ADDRESS) void finish((key) => (saved ? api.connectSaved(saved.id, at, key) : api.connect(at, key)), onDismiss);
    else void finish((key) => api.pair(at, code.trim(), key), () => land(at));
  };

  const onEnter = (event: KeyboardEvent) => {
    if (event.key === "Enter") submit();
  };
</script>

{#snippet progress()}
  <LinearProgress />
{/snippet}

<CompactDialog
  title={saved && selected === ADDRESS ? t("DEVICE_CONNECT_TO", saved.name) : t("DEVICE_PAIR")}
  description={t(DESCRIPTIONS[selected])}
  header={waiting ? progress : undefined}
  {onDismiss}
>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    {#if selected !== QR}
      <Button onclick={submit} enabled={complete && !waiting}>{t(selected === ADDRESS ? "CONNECT" : "DEVICE_PAIR")}</Button>
    {/if}
  {/snippet}
  <div class="flex flex-col items-center gap-4">
    <SegmentedButtons {options} {selected} onSelect={(index) => (selected = index)} shortcuts={false} fill />
    {#if failed}
      <ErrorText text={failed} class="w-full" />
    {/if}
    {#if selected === QR}
      {#if qrText}
        <QrCode text={qrText} />
      {:else}
        <div class="size-52 shrink-0 rounded-lg bg-surface-variant"></div>
      {/if}
      <p class={QR_HINT_CLASS}>{t("DEVICE_PAIR_QR_HINT")}</p>
    {:else}
      <div class="flex w-full flex-col gap-3">
        <InputField
          value={address}
          oninput={(value) => (address = value)}
          label={t("DEVICE_PAIR_ADDRESS")}
          placeholder={ADDRESS_HINT}
          mono
          singleLine
          autofocus
          autoselect={typedFrom}
          enterKeyHint={selected === ADDRESS ? "go" : "next"}
          onkeydown={selected === ADDRESS ? onEnter : undefined}
        />
        {#if selected === CODE}
          <InputField
            value={code}
            oninput={(value) => (code = value)}
            label={t("DEVICE_PAIR_CODE")}
            placeholder={CODE_HINT}
            mono
            singleLine
            integer
            enterKeyHint="go"
            onkeydown={onEnter}
          />
        {/if}
      </div>
      <p class="text-center text-body-sm text-on-surface-variant">
        {selected === CODE ? t("DEVICE_PAIR_CODE_HINT") : paired ? t("DEVICE_PAIRED_HINT", paired) : t("DEVICE_CONNECT_HINT")}
      </p>
    {/if}
  </div>
</CompactDialog>
