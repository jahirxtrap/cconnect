import { Trails, type Onward } from "$lib/app/trails.svelte";
import { connectionFailureText, toConnectionFailure, type ServerSshHost } from "$lib/data/connectionModels";
import { ListedWatch, placeKey, type FilePlace } from "$lib/screens/shared/fileStore.svelte";
import type { Profile } from "$lib/services/backend.svelte";
import { connections } from "$lib/services/connections.svelte";
import { createRemoteFilesApi, type RemoteFilesApi } from "$lib/services/remoteFilesApi";
import type { RemotePlace } from "$lib/services/remoteFileUrl";

/** An SSH host's files left open, with the folder shown and what was listed. */
export class HostBrowsing implements FilePlace {
  failure = $state<string | null>(null);
  path: string;
  readonly key = placeKey();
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

interface HostView {
  files: HostBrowsing | null;
  terminal: string | null;
}

const sameView = (one: HostView, other: HostView) => one.files === other.files && one.terminal === other.terminal;

class HostViews {
  #opened = $state.raw<Record<string, HostBrowsing | null>>({});
  #trails = new Trails<HostView>(sameView);

  of(profile: Profile): HostBrowsing | null {
    return (profile && this.#opened[profile.id]) || null;
  }

  show(profile: Profile, browsing: HostBrowsing | null) {
    if (profile) this.#opened = { ...this.#opened, [profile.id]: browsing };
  }

  leave(profile: Profile) {
    if (!profile) return;
    this.#trails.leave(profile.id, () => this.#view(profile), () => {
      if (connections.openedOf(profile)) connections.open(profile, null);
      else this.show(profile, null);
    });
  }

  ahead(profile: Profile): Onward | null {
    if (!profile) return null;
    return this.#trails.ahead(profile.id, this.#view(profile), ({ files, terminal }) => () => {
      this.show(profile, files);
      connections.open(profile, terminal);
    });
  }

  #view(profile: Profile): HostView {
    return { files: this.of(profile), terminal: connections.openedOf(profile) };
  }
}

export const hostViews = new HostViews();
