import { connectionFailureText, toConnectionFailure, type ServerSshHost } from "$lib/data/connectionModels";
import { ListedWatch, type FilePlace } from "$lib/screens/shared/fileStore.svelte";
import type { Profile } from "$lib/services/backend.svelte";
import { createRemoteFilesApi, type RemoteFilesApi } from "$lib/services/remoteFilesApi";
import type { RemotePlace } from "$lib/services/remoteFileUrl";

/** An SSH host's files left open, with the folder shown and what was listed. */
export class HostBrowsing implements FilePlace {
  failure = $state<string | null>(null);
  path: string;
  readonly profile: Profile;
  readonly host: ServerSshHost;
  readonly place: RemotePlace;
  readonly api: RemoteFilesApi;
  readonly watch: ListedWatch;

  constructor(profile: Profile, host: ServerSshHost, home: string) {
    this.profile = profile;
    this.host = host;
    this.path = home;
    this.place = { kind: "host", id: host.id };
    const words = (raw: unknown) => connectionFailureText(toConnectionFailure(raw), host.host);
    this.api = createRemoteFilesApi(profile, this.place, (raw) => (this.failure = words(raw)));
    this.watch = new ListedWatch((path) => this.api.list(path), words);
  }
}

class HostViews {
  #opened = $state.raw<Record<string, HostBrowsing | null>>({});

  of(profile: Profile): HostBrowsing | null {
    return (profile && this.#opened[profile.id]) || null;
  }

  show(profile: Profile, browsing: HostBrowsing | null) {
    if (profile) this.#opened = { ...this.#opened, [profile.id]: browsing };
  }
}

export const hostViews = new HostViews();
