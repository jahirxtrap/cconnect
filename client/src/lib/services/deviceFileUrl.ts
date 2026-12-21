import { decodePath, encodePath } from "$lib/data/paths";
import { backend, baseUrlOf, type Profile } from "./backend.svelte";

const DEVICES = "/devices/";
const STORAGE = "storage";

const devicesPrefix = (profile: Profile) => `${baseUrlOf(profile)}${DEVICES}`;

export const deviceStorageRoot = (serial: string) => `${DEVICES}${encodeURIComponent(serial)}/${STORAGE}`;

export const deviceFileUrl = (profile: Profile, serial: string, path: string) =>
  `${baseUrlOf(profile)}${deviceStorageRoot(serial)}/${encodePath(path)}`;

export const isDeviceUrl = (url: string, profile: Profile) => url.startsWith(devicesPrefix(profile));

export const deviceFileOf = (
  url: string,
  profile: Profile = backend.active,
): { serial: string; path: string } | null => {
  if (!isDeviceUrl(url, profile)) return null;
  const [serial, route, ...path] = url.slice(devicesPrefix(profile).length).split("?")[0].split("/");
  return route === STORAGE && path.length ? { serial: decodePath(serial), path: decodePath(path.join("/")) } : null;
};
