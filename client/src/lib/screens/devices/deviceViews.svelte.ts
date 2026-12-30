import { Trails, type Onward } from "$lib/app/trails.svelte";
import { deviceFailureParts, deviceFilesFailureText, toDeviceFailure, type DeviceInfo } from "$lib/data/deviceModels";
import { ListedWatch, placeKey, type FilePlace } from "$lib/screens/shared/fileStore.svelte";
import type { Profile } from "$lib/services/backend.svelte";
import { createDeviceStorageApi, type StorageUnit } from "$lib/services/deviceStorageApi";

/** A device's files left open, with the folder shown and what was listed. */
export class DeviceBrowsing implements FilePlace {
  units = $state.raw<StorageUnit[] | null>(null);
  remounting = $state(false);
  refusal = $state<string | null>(null);
  failure = $state<string | null>(null);
  path = "";
  readonly key = placeKey();
  readonly profile: Profile;
  readonly device: DeviceInfo;
  readonly api: ReturnType<typeof createDeviceStorageApi>;
  readonly watch: ListedWatch;

  constructor(profile: Profile, device: DeviceInfo) {
    this.profile = profile;
    this.device = device;
    const words = (raw: unknown) => deviceFilesFailureText(toDeviceFailure(raw));
    this.api = createDeviceStorageApi(profile, device.serial, (raw) => (this.failure = words(raw)));
    this.watch = new ListedWatch((path) => this.api.list(path), words, () => this.#loadUnits());
  }

  async allowUsb(allowed: boolean) {
    this.remounting = true;
    this.refusal = null;
    const done = await this.api.allowUsb(allowed);
    if (done.ok) this.units = done.value;
    else this.refusal = deviceFailureParts(done.failure).text;
    this.remounting = false;
  }

  async #loadUnits() {
    this.units = (await this.api.units()) ?? this.units;
  }
}

interface DeviceView {
  screen: string | null;
  files: DeviceBrowsing | null;
  log: DeviceInfo | null;
}

const LIST: DeviceView = { screen: null, files: null, log: null };

const sameView = (one: DeviceView, other: DeviceView) =>
  one.screen === other.screen && one.files === other.files && one.log?.serial === other.log?.serial;

class DeviceViews {
  #views = $state.raw<Record<string, DeviceView>>({});
  #trails = new Trails<DeviceView>(sameView);

  of(profile: Profile): DeviceView {
    return (profile && this.#views[profile.id]) || LIST;
  }

  show(profile: Profile, change: Partial<DeviceView>) {
    if (profile) this.#views = { ...this.#views, [profile.id]: { ...this.of(profile), ...change } };
  }

  leave(profile: Profile) {
    if (!profile) return;
    const { log, files } = this.of(profile);
    const closed = log ? { log: null } : files ? { files: null } : { screen: null };
    this.#trails.leave(profile.id, () => this.of(profile), () => this.show(profile, closed));
  }

  ahead(profile: Profile): Onward | null {
    return profile && this.#trails.ahead(profile.id, this.of(profile), (view) => () => this.show(profile, view));
  }
}

export const deviceViews = new DeviceViews();
