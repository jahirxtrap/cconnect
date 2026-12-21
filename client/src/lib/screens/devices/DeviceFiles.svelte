<script lang="ts">
  import Smartphone from "@lucide/svelte/icons/smartphone";
  import Usb from "@lucide/svelte/icons/usb";
  import { onMount, untrack } from "svelte";
  import { DEVICE_READY, type DeviceInfo } from "$lib/data/deviceModels";
  import { formatSize, joined } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import { ListedWatch, type FileStore } from "$lib/screens/shared/fileStore.svelte";
  import SharedScreen from "$lib/screens/shared/SharedScreen.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { deviceFileUrl } from "$lib/services/deviceFileUrl";
  import {
    createDeviceStorageApi,
    deviceUploads,
    type StorageKind,
    type StorageUnit,
  } from "$lib/services/deviceStorageApi";
  import { devices } from "$lib/services/devices.svelte";
  import CardPanel from "$lib/ui/CardPanel.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import type { IconSource } from "$lib/ui/icons";
  import MetricBar from "$lib/ui/MetricBar.svelte";
  import SdCardIcon from "$lib/ui/SdCardIcon.svelte";

  interface Props {
    device: DeviceInfo;
    onBack: () => void;
  }

  const { device, onBack }: Props = $props();

  const PERCENT = 100;
  const UNIT_LOOK: Record<StorageKind, { label: string; icon: IconSource }> = {
    internal: { label: "STORAGE_INTERNAL", icon: Smartphone },
    card: { label: "STORAGE_CARD", icon: SdCardIcon },
    usb: { label: "STORAGE_USB", icon: Usb },
  };

  const profile = backend.active;
  const { serial, name } = untrack(() => device);
  const api = createDeviceStorageApi(profile, serial);
  const ready = $derived(
    devices.stateOf(profile)?.devices.some((item) => item.serial === serial && item.state === DEVICE_READY) ?? false,
  );

  let units = $state.raw<StorageUnit[] | null>(null);

  const loadUnits = async () => {
    units = (await api.units()) ?? units;
  };

  const unitName = (unit: StorageUnit) => joined(t(UNIT_LOOK[unit.kind].label), unit.label);

  onMount(loadUnits);

  const store: FileStore = {
    id: `device|${serial}`,
    get title() {
      return joined(t("FILES"), name);
    },
    watch: new ListedWatch(async (path) => (path ? api.list(path) : []), () => void loadUnits()),
    api,
    uploads: deviceUploads(profile, serial),
    shared: false,
    get root() {
      return units?.length === 1 ? units[0].id : "";
    },
    lobby,
    urlOf: (path) => deviceFileUrl(profile, serial, path),
    nameOf: (path) => {
      const unit = units?.find((item) => item.id === path);
      return unit && unitName(unit);
    },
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
        <CardPanel dense onclick={() => open(unit.id)}>
          <MetricBar
            icon={UNIT_LOOK[unit.kind].icon}
            inline
            title={unitName(unit)}
            subtitle="{formatSize(unit.used)} / {formatSize(unit.total)}"
            percent={unit.total ? (unit.used / unit.total) * PERCENT : 0}
          />
        </CardPanel>
      {/each}
    </div>
  {:else}
    <CenteredProgress class="flex-1" />
  {/if}
{/snippet}

<SharedScreen {store} />
