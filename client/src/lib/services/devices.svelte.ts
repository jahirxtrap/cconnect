import { toDevicesState, type DevicesState } from "$lib/data/deviceModels";
import { keyRefused } from "$lib/data/keyGate.svelte";
import type { EnvironmentProfile, Profile } from "./backend.svelte";
import { createDevicesApi } from "./devicesApi";
import { KeyedStates } from "./keyedStates.svelte";

class Devices extends KeyedStates<DevicesState> {
  protected async read(profile: EnvironmentProfile, key: string) {
    const result = await createDevicesApi(() => profile).state(key);
    return { value: result.ok ? result.value : null, refused: keyRefused(result) };
  }

  connect(profile: Profile): () => void {
    if (!profile) return () => {};
    const socket = this.follow(profile, "/devices/ws", toDevicesState);
    return () => socket.close();
  }
}

export const devices = new Devices();
