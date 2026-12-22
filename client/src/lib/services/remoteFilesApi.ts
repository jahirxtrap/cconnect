import { fileNameOf } from "$lib/data/paths";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import { transfers, type TransferRun } from "$lib/data/transfers.svelte";
import { authHeadersOf, lockedProjectOf, type Profile } from "./backend.svelte";
import { createHttp, outcomeOf, type HttpClient, type Outcome } from "./http";
import { remoteFileUrl, remoteRoot, type RemotePlace } from "./remoteFileUrl";
import { downloadUrl, fileApiAt, parseEntry, type SharedEntry } from "./sharedApi";
import type { UploadTarget } from "./uploadApi";

type Wire = Record<string, unknown>;

type Refused = (raw: unknown) => void;

const PERCENT = 100;

export const remoteHttp = (profile: Profile) => createHttp(() => profile, () => securityKeys.headersFor(profile));

export const remoteUploads = (profile: Profile, place: RemotePlace): UploadTarget => ({
  key: `${place.kind}|${profile?.id ?? ""}|${place.id}`,
  url: (path, policy) => `${remoteFileUrl(profile, place, path)}?policy=${policy}`,
  headers: () => ({ ...authHeadersOf(profile), ...securityKeys.headersFor(profile) }),
});

/** The same client, telling why the machine refused what it was asked. */
const telling = (client: HttpClient, refused: Refused): HttpClient => {
  const ask = async <T>(...args: Parameters<HttpClient["call"]>): Promise<T | null> => {
    const result = await client.call<T>(...args);
    if (result.ok) return result.data ?? ({} as T);
    refused(result.data);
    return null;
  };
  return {
    ...client,
    get: (path, query, timeout) => ask("GET", path, query, undefined, timeout),
    post: (path, body) => ask("POST", path, undefined, body ?? {}),
    delete: (path, query) => ask("DELETE", path, query),
  };
};

export const createRemoteFilesApi = (profile: Profile, place: RemotePlace, refused?: Refused) => {
  const plain = remoteHttp(profile);
  const client = refused ? telling(plain, refused) : plain;
  const root = remoteRoot(place);
  return {
    ...fileApiAt(client, root),

    async list(path: string): Promise<Outcome<SharedEntry[], unknown>> {
      const result = await plain.call<Wire[]>("GET", root, { path });
      return outcomeOf(result, (rows) => rows.map(parseEntry), (raw) => raw);
    },

    async toShared(path: string): Promise<string | null> {
      let saved = null as string | null;
      const run: TransferRun = async (onProgress, signal, _keep, land) => {
        const told = (line: Wire) => {
          if (typeof line.percent === "number") onProgress(line.percent / PERCENT);
          if (typeof line.path === "string") saved = line.path;
        };
        const done = await client.lines(`${root}/shared`, { path, project: lockedProjectOf(profile) }, told, signal);
        if (!done || saved === null) return false;
        land(downloadUrl(saved, profile));
        return true;
      };
      const url = remoteFileUrl(profile, place, path);
      return (await transfers.task("upload", fileNameOf(path), run, url, "queue")) ? saved : null;
    },
  };
};

export type RemoteFilesApi = ReturnType<typeof createRemoteFilesApi>;
