import { securityKeys } from "$lib/data/securityKeys.svelte";
import { isTauri } from "$lib/platform";
import { authHeadersOf, socketUrlOf, type Profile } from "./backend.svelte";

export interface DevicePort {
  local: number;
  server: number;
  environment: string;
}

const invoker = () => import("@tauri-apps/api/core");

class ServerPorts {
  #open = $state<DevicePort[]>([]);

  of(profile: Profile): DevicePort[] {
    return profile ? this.#open.filter((item) => item.environment === profile.id) : [];
  }

  async refresh() {
    if (!isTauri) return;
    const { invoke } = await invoker();
    this.#open = await invoke<DevicePort[]>("port_list");
  }

  /** Opens a port of this device that reaches the server's own port, and answers the one it bound. */
  async open(profile: Profile, server: number, local: number): Promise<number> {
    const { invoke } = await invoker();
    const bound = await invoke<number>("port_open", {
      url: socketUrlOf(profile, `/connections/ports/${server}`),
      headers: authHeadersOf(profile),
      key: securityKeys.keyFor(profile),
      server,
      local,
      environment: profile?.id ?? "",
    });
    await this.refresh();
    return bound;
  }

  async close(local: number) {
    const { invoke } = await invoker();
    await invoke("port_close", { local });
    await this.refresh();
  }
}

export const serverPorts = new ServerPorts();
