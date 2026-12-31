<script lang="ts">
  import Smartphone from "@lucide/svelte/icons/smartphone";
  import Usb from "@lucide/svelte/icons/usb";
  import { untrack } from "svelte";
  import { DEVICE_READY } from "$lib/data/deviceModels";
  import { formatSize, joined } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import type { FileStore } from "$lib/screens/shared/fileStore.svelte";
  import SharedScreen from "$lib/screens/shared/SharedScreen.svelte";
  import { deviceStorage, type StorageKind, type StorageUnit } from "$lib/services/deviceStorageApi";
  import { devices } from "$lib/services/devices.svelte";
  import { remoteUploads } from "$lib/services/remoteFilesApi";
  import { remoteFileUrl } from "$lib/services/remoteFileUrl";
  import Button from "$lib/ui/Button.svelte";
  import CardPanel from "$lib/ui/CardPanel.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import type { IconSource } from "$lib/ui/icons";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import MetricBar from "$lib/ui/MetricBar.svelte";
  import SdCardIcon from "$lib/ui/SdCardIcon.svelte";
  import type { DeviceBrowsing } from "./deviceViews.svelte";

  interface Props {
    browsing: DeviceBrowsing;
    onBack: () => void;
  }

  const { browsing, onBack }: Props = $props();

  const PERCENT = 100;
  const BLOCKED: StorageUnit["access"] = "blocked";
  const UNIT_LOOK: Record<StorageKind, { label: string; icon: IconSource }> = {
    internal: { label: "STORAGE_INTERNAL", icon: Smartphone },
    card: { label: "STORAGE_CARD", icon: SdCardIcon },
    usb: { label: "STORAGE_USB", icon: Usb },
  };

  const place = untrack(() => browsing);
  const { profile, api, watch } = place;
  const { serial, name } = place.device;
  const units = $derived(place.units);
  const granted = $derived(units?.some((unit) => unit.access === "granted") ?? false);
  const switchable = $derived(granted || (units?.some((unit) => unit.access === BLOCKED) ?? false));

  let asking = $state<boolean | null>(null);

  const ready = $derived(
    devices.stateOf(profile)?.devices.some((item) => item.serial === serial && item.state === DEVICE_READY) ?? false,
  );

  const unitName = (unit: StorageUnit) => joined(t(UNIT_LOOK[unit.kind].label), unit.label);

  const store: FileStore = {
    id: `device|${serial}`,
    get title() {
      return joined(t("FILES"), name);
    },
    watch,
    place,
    api,
    uploads: remoteUploads(profile, deviceStorage(serial)),
    shared: false,
    get root() {
      return units?.length === 1 ? units[0].id : "";
    },
    lobby,
    get lobbyOptions() {
      return switchable ? lobbyOptions : undefined;
    },
    urlOf: (path) => remoteFileUrl(profile, deviceStorage(serial), path),
    nameOf: (path) => {
      const unit = units?.find((item) => item.id === path);
      return unit && unitName(unit);
    },
    lost: (path) =>
      !!path && !!units && !units.some((unit) => unit.access !== BLOCKED && `${path}/`.startsWith(`${unit.id}/`)),
    toShared: api.toShared,
    outage: () =>
      ready ? null : { icon: Smartphone, text: t("DEVICE_DISCONNECTED"), detail: t("DEVICE_FILES_RECONNECT", name) },
    onBack: () => onBack(),
  };
</script>

{#snippet lobby(open: (path: string) => void)}
  {#if units && !store.root}
    <div class="flex flex-col gap-2.5">
      {#each units as unit (unit.id)}
        {#if unit.access === BLOCKED || (place.remounting && unit.kind === "usb")}
          {@render blockedUnit(unit)}
        {:else}
          <CardPanel dense onclick={() => open(unit.id)}>
            <MetricBar
              icon={UNIT_LOOK[unit.kind].icon}
              inline
              title={unitName(unit)}
              subtitle="{formatSize(unit.used)} / {formatSize(unit.total)}"
              percent={unit.total ? (unit.used / unit.total) * PERCENT : 0}
            />
          </CardPanel>
        {/if}
      {/each}
    </div>
  {:else}
    <CenteredProgress class="flex-1" />
  {/if}
{/snippet}

{#snippet blockedUnit(unit: StorageUnit)}
  {const UnitIcon = $derived(UNIT_LOOK[unit.kind].icon)}
  <CardPanel dense>
    <div class="flex items-center gap-2">
      <UnitIcon size={16} class="shrink-0 text-on-surface-variant" />
      <div class="min-w-0 flex-1">
        <p class="truncate text-item-title">{unitName(unit)}</p>
        <p class="text-body-sm {place.refusal ? 'text-red' : 'text-on-surface-variant'}">
          {place.refusal ?? (unit.access === BLOCKED ? t("STORAGE_USB_BLOCKED") : formatSize(unit.total))}
        </p>
      </div>
      {#if unit.access === BLOCKED}
        <Button small needsServer variant="outlined" enabled={!place.remounting} onclick={() => (asking = true)}>
          {t("PERMISSION_ALLOW")}
        </Button>
      {/if}
    </div>
    {#if place.remounting}
      <LinearProgress class="mt-2" />
    {/if}
  </CardPanel>
{/snippet}

{#snippet lobbyOptions()}
  <MenuItem
    icon={Usb}
    text={t("STORAGE_USB_ALLOW")}
    selected={granted}
    needsServer
    enabled={!place.remounting}
    onclick={() => (asking = !granted)}
  />
{/snippet}

<SharedScreen {store} />

{#if asking !== null}
  {const allowed = $derived(asking)}
  <ConfirmDialog
    title={t("STORAGE_USB_ALLOW")}
    text={t("STORAGE_USB_CONFIRM")}
    confirmLabel={t(allowed ? "PERMISSION_ALLOW" : "PERMISSION_DENY")}
    onConfirm={() => {
      void place.allowUsb(allowed);
      asking = null;
    }}
    onDismiss={() => (asking = null)}
  />
{/if}
