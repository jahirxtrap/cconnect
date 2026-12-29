<script lang="ts">
  import { untrack } from "svelte";
  import { deviceFailureText, type DevicesState, type EmulatorCatalog, type EmulatorImage } from "$lib/data/deviceModels";
  import { formatSize } from "$lib/data/format";
  import { GatedRequest } from "$lib/data/gatedRequest.svelte";
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import type { Profile } from "$lib/services/backend.svelte";
  import type { DevicesApi, PackageSource } from "$lib/services/devicesApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import ScrollCard from "$lib/ui/ScrollCard.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";

  interface Props {
    image: EmulatorImage;
    subtitle: string;
    catalog: EmulatorCatalog;
    archive: PackageSource | null;
    server: Profile;
    api: DevicesApi;
    gate: KeyGate;
    onCreated: (state: DevicesState) => void;
    onDismiss: () => void;
  }

  const { image, subtitle, catalog, archive, server, api, gate, onCreated, onDismiss }: Props = $props();

  let profile = $state(untrack(() => catalog.profiles[0]?.id ?? ""));
  let name = $state("");
  let named = $state(false);
  let showLicense = $state(false);

  const request = new GatedRequest(untrack(() => gate), untrack(() => server), deviceFailureText);
  const busy = $derived(request.busy);
  const failed = $derived(request.failure);

  const profileName = $derived(catalog.profiles.find((item) => item.id === profile)?.name ?? "");
  const shown = $derived(named ? name : `${profileName} API ${image.api}`);
  const licenseText = $derived(image.licenses.map((id) => catalog.licenses[id] ?? "").filter(Boolean).join("\n\n"));
  const short = $derived(catalog.free < image.space);
  const acceleration = $derived(catalog.acceleration);

  const create = async () => {
    const result = await request.hold((key) =>
      api.createEmulator({ image: image.id, profile, name: shown.trim(), accept: image.licenses, archive }, key),
    );
    if (result.ok) onCreated(result.value);
  };
</script>

{#snippet progress()}
  <LinearProgress />
{/snippet}

<CompactDialog title={t("DEVICE_API", image.api)} {subtitle} header={busy ? progress : undefined} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void create()} enabled={!busy && !short && shown.trim() !== ""}>
      {t(image.download > 0 ? "EMULATOR_DOWNLOAD_CREATE" : "CREATE")}
    </Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField
      value={shown}
      oninput={(value) => {
        name = value;
        named = true;
      }}
      label={t("NAME")}
      singleLine
    />
    <SelectField
      label={t("MODEL")}
      selected={profile}
      options={catalog.profiles.map((item) => ({ value: item.id, label: item.name }))}
      onSelect={(value) => (profile = value)}
    />
    {#if acceleration && !acceleration.ok}
      <ErrorText text={t("EMULATOR_NO_ACCELERATION", acceleration.detail)} />
    {/if}
    {#if image.download > 0}
      <p class="text-body-sm text-on-surface-variant">
        {short
          ? t("EMULATOR_NO_SPACE", formatSize(image.space), formatSize(catalog.free))
          : t("SERVER_DOWNLOAD_NOTE",formatSize(image.download))}
      </p>
    {/if}
    {#if licenseText}
      <p class="text-body-sm text-on-surface-variant">{t("EMULATOR_LICENSE_NOTE")}</p>
      <div>
        <Button variant="outlined" small onclick={() => (showLicense = !showLicense)}>
          {t(showLicense ? "EMULATOR_LICENSE_HIDE" : "EMULATOR_LICENSE_SHOW")}
        </Button>
      </div>
      {#if showLicense}
        <ScrollCard frame="max-h-60 rounded-panel" class="selectable scrollbar-thin">
          <p class="px-2.5 py-2 text-body-sm whitespace-pre-wrap text-on-surface-variant">{licenseText}</p>
        </ScrollCard>
      {/if}
    {/if}
    {#if failed}
      <ErrorText text={failed} />
    {/if}
  </div>
</CompactDialog>
