import { t } from "$lib/i18n/index.svelte";
import { backend, profileKey } from "$lib/services/backend.svelte";
import { isLocalProfile, localServer } from "$lib/services/localServer.svelte";
import { systemApi, type ServerUpdate } from "$lib/services/systemApi";

interface UpdateState {
  repo: ServerUpdate | null;
  checking: boolean;
  updating: boolean;
  failure: string | null;
}

const IDLE: UpdateState = { repo: null, checking: false, updating: false, failure: null };

class ServerUpdates {
  #states = $state<Record<string, UpdateState>>({});

  readonly current = $derived(this.#states[profileKey(backend.active)] ?? IDLE);

  #set(key: string, patch: Partial<UpdateState>) {
    this.#states[key] = { ...(this.#states[key] ?? IDLE), ...patch };
  }

  #managedHere() {
    const info = localServer.info;
    return localServer.native && info.managed && isLocalProfile(backend.active, info.port);
  }

  async #look(key: string) {
    this.#set(key, { checking: true });
    this.#set(key, { repo: await systemApi.checkUpdate(), checking: false });
  }

  async check() {
    const key = profileKey(backend.active);
    this.#set(key, { failure: null });
    await this.#look(key);
  }

  recheck() {
    const key = profileKey(backend.active);
    const known = this.#states[key];
    if (known && !known.updating) void this.#look(key);
  }

  ensure() {
    if (!this.#states[profileKey(backend.active)]) void this.check();
  }

  async #apply(repo: ServerUpdate | null, managed: boolean) {
    if (!repo?.changed) return;
    if (repo.source === "package" && managed) localServer.restart();
    else await systemApi.restart();
  }

  async run() {
    const key = profileKey(backend.active);
    const managed = this.current.repo?.source === "package" && this.#managedHere();
    this.#set(key, { updating: true });
    if (managed) {
      const output = await localServer.update();
      const repo = await systemApi.checkUpdate();
      const failure = output === null ? t("SERVER_UPDATE_FAILED") : null;
      this.#set(key, { updating: false, repo, failure });
      if (!failure) await this.#apply(repo, true);
      return;
    }
    const result = await systemApi.update();
    const repo = result ?? this.#states[key]?.repo ?? null;
    this.#set(key, { updating: false, repo });
    await this.#apply(repo, false);
  }
}

export const serverUpdates = new ServerUpdates();
