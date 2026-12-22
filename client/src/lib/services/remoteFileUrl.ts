import { decodePath, encodePath } from "$lib/data/paths";
import { backend, baseUrlOf, type Profile } from "./backend.svelte";

export type RemoteKind = "device" | "host";

export interface RemotePlace {
  kind: RemoteKind;
  id: string;
}

export interface RemoteFile {
  place: RemotePlace;
  path: string;
}

const ROUTES: Record<RemoteKind, { places: string; files: string }> = {
  device: { places: "/devices/", files: "storage" },
  host: { places: "/connections/hosts/", files: "files" },
};

const KINDS = Object.keys(ROUTES) as RemoteKind[];

const prefixOf = (profile: Profile, kind: RemoteKind) => `${baseUrlOf(profile)}${ROUTES[kind].places}`;

const kindOf = (url: string, profile: Profile) => KINDS.find((kind) => url.startsWith(prefixOf(profile, kind)));

export const remoteRoot = ({ kind, id }: RemotePlace) => `${ROUTES[kind].places}${encodeURIComponent(id)}/${ROUTES[kind].files}`;

export const remoteFileUrl = (profile: Profile, place: RemotePlace, path: string) =>
  `${baseUrlOf(profile)}${remoteRoot(place)}/${encodePath(path)}`;

export const isRemoteUrl = (url: string, profile: Profile) => kindOf(url, profile) !== undefined;

export const remoteFileOf = (url: string, profile: Profile = backend.active): RemoteFile | null => {
  const kind = kindOf(url, profile);
  if (!kind) return null;
  const [id, route, ...path] = url.slice(prefixOf(profile, kind).length).split("?")[0].split("/");
  return route === ROUTES[kind].files && path.length ? { place: { kind, id: decodePath(id) }, path: decodePath(path.join("/")) } : null;
};
