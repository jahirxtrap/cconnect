<script lang="ts">
  import MonitorSmartphone from "@lucide/svelte/icons/monitor-smartphone";
  import { untrack } from "svelte";
  import {
    deviceFailureText,
    type DevicesState,
    type EmulatorCatalog,
    type EmulatorImage,
  } from "$lib/data/deviceModels";
  import { formatSize, joined } from "$lib/data/format";
  import { GatedRequest } from "$lib/data/gatedRequest.svelte";
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import { transfers } from "$lib/data/transfers.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import type { Profile } from "$lib/services/backend.svelte";
  import type { DevicesApi, PackageSource } from "$lib/services/devicesApi";
  import { UPLOAD_DIR } from "$lib/services/uploadApi";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import AndroidIcon from "$lib/ui/AndroidIcon.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import CompactDialog, { DIALOG_SECTIONS_CLASS } from "$lib/ui/CompactDialog.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import ListRow from "$lib/ui/ListRow.svelte";
  import PathPickerDialog from "$lib/ui/PathPickerDialog.svelte";
  import SectionHeader from "$lib/ui/SectionHeader.svelte";
  import EmulatorCreateDialog from "./EmulatorCreateDialog.svelte";

  interface Props {
    server: Profile;
    api: DevicesApi;
    gate: KeyGate;
    onCreated: (state: DevicesState) => void;
    onDismiss: () => void;
  }

  interface Choice {
    image: EmulatorImage;
    archive: PackageSource | null;
    licenses: Record<string, string>;
  }

  const ARCHIVE_TYPES = ".zip,application/zip";

  const { server, api, gate, onCreated, onDismiss }: Props = $props();

  let catalog = $state<EmulatorCatalog | null>(null);
  let complete = $state(false);
  let chosen = $state<Choice | null>(null);
  let browsing = $state(false);

  const request = new GatedRequest(untrack(() => gate), untrack(() => server), deviceFailureText);
  const reading = $derived(request.busy);
  const failed = $derived(request.failure);

  const installed = $derived((catalog?.images ?? []).filter((image) => image.installed));
  const available = $derived((catalog?.images ?? []).filter((image) => !image.installed));

  const subtitleOf = (image: EmulatorImage) => {
    const size = image.installed ? image.size : image.download;
    return joined(image.label, !!size && formatSize(size));
  };

  const fetchCatalog = async (local: boolean) => {
    const result = await request.ask((key) => api.catalog(key, local));
    if (!result.ok) return false;
    catalog = result.value;
    complete = !local;
    return true;
  };

  const load = async () => {
    if (await fetchCatalog(true)) await fetchCatalog(false);
  };

  $effect(() => {
    untrack(() => void load());
  });

  const openArchive = async (archive: PackageSource) => {
    browsing = false;
    const result = await request.hold((key) => api.describeArchive(archive, key));
    if (result.ok) chosen = { image: result.value.image, archive, licenses: result.value.licenses };
  };

  const uploadArchive = async (file: File) => {
    browsing = false;
    request.busy = true;
    request.failure = null;
    const path = await transfers.upload(file, UPLOAD_DIR);
    request.busy = false;
    if (path) void openArchive({ project: null, path });
    else request.failure = t("CONNECTION_ERROR");
  };

  const created = (state: DevicesState) => {
    onCreated(state);
    onDismiss();
  };
</script>

{#snippet progress()}
  <LinearProgress />
{/snippet}

{#snippet imageRow(image: EmulatorImage)}
  <ListRow
    icon={MonitorSmartphone}
    iconBadge={AndroidIcon}
    title={t("DEVICE_API", image.api)}
    subtitle={subtitleOf(image)}
    onclick={() => (chosen = { image, archive: null, licenses: {} })}
  />
{/snippet}

<CompactDialog
  title={t("EMULATOR_CREATE")}
  header={reading ? progress : undefined}
  {onDismiss}
  fullHeight
  loading={!catalog && !failed}
>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CLOSE")}</Button>
  {/snippet}
  <div class={DIALOG_SECTIONS_CLASS}>
    {#if failed}
      <ErrorText text={failed} class="pb-2" />
    {/if}
    {#if catalog}
      {#if catalog.failure}
        <ErrorText text={t("EMULATOR_CATALOG_OFFLINE")} class="pb-2" />
      {/if}
      {#if installed.length}
        <SectionHeader label={t("EMULATOR_IMAGES_INSTALLED")} />
        {#each installed as image (image.id)}
          {@render imageRow(image)}
        {/each}
      {/if}
      <div class="mt-1 mb-2">
        <ActionButton text={t("IMPORT_FROM_FILE")} enabled={!reading} onclick={() => (browsing = true)} class="w-full" />
      </div>
      {#if !complete || available.length}
        <SectionHeader label={t("EMULATOR_IMAGES_AVAILABLE")} divider />
        {#each available as image (image.id)}
          {@render imageRow(image)}
        {/each}
      {/if}
      {#if !complete}
        <CenteredProgress class="flex-1" />
      {:else if !catalog.images.length}
        <EmptyState text={t("EMULATOR_IMAGES_NONE")} class="flex-1" />
      {/if}
    {/if}
  </div>
</CompactDialog>

{#if browsing}
  <PathPickerDialog
    mode="file"
    accept={ARCHIVE_TYPES}
    onUpload={(file) => void uploadArchive(file)}
    onConfirm={(path) => void openArchive({ project: null, path })}
    onDismiss={() => (browsing = false)}
  />
{/if}

{#if chosen && catalog}
  {const choice = $derived(chosen)}
  <EmulatorCreateDialog
    image={choice.image}
    subtitle={subtitleOf(choice.image)}
    catalog={{ ...catalog, licenses: { ...catalog.licenses, ...choice.licenses } }}
    archive={choice.archive}
    {server}
    {api}
    {gate}
    onCreated={created}
    onDismiss={() => (chosen = null)}
  />
{/if}
