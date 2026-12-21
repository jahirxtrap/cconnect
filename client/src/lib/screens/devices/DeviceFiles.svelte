<script lang="ts">
  import Smartphone from "@lucide/svelte/icons/smartphone";
  import { untrack } from "svelte";
  import { DEVICE_READY, type DeviceInfo } from "$lib/data/deviceModels";
  import { joined } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import { ListedWatch, type FileStore } from "$lib/screens/shared/fileStore.svelte";
  import SharedScreen from "$lib/screens/shared/SharedScreen.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { createDeviceStorageApi, deviceFileUrl, deviceUploads } from "$lib/services/deviceStorageApi";
  import { devices } from "$lib/services/devices.svelte";

  interface Props {
    device: DeviceInfo;
    onBack: () => void;
  }

  const { device, onBack }: Props = $props();

  const profile = backend.active;
  const { serial, name } = untrack(() => device);
  const api = createDeviceStorageApi(profile, serial);
  const ready = $derived(
    devices.stateOf(profile)?.devices.some((item) => item.serial === serial && item.state === DEVICE_READY) ?? false,
  );

  const store: FileStore = {
    id: `device|${serial}`,
    get title() {
      return joined(t("FILES"), name);
    },
    watch: new ListedWatch((path) => api.list(path)),
    api,
    uploads: deviceUploads(profile, serial),
    shared: false,
    urlOf: (path) => deviceFileUrl(profile, serial, path),
    toShared: (path, onProgress, signal) => api.toShared(path, onProgress, signal),
    outage: () =>
      ready ? null : { icon: Smartphone, text: t("DEVICE_DISCONNECTED"), detail: t("DEVICE_FILES_RECONNECT", name) },
    onBack: () => onBack(),
  };
</script>

<SharedScreen {store} />
