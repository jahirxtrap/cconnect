import { extensionOf } from "$lib/data/paths";
import { holdsManifest } from "$lib/design/packs/archive";
import { isPackFile, PACK_MIME } from "$lib/design/packs/schema";
import { contentOf, type LocalFile } from "$lib/platform/deviceFile";
import { fetchShared } from "$lib/services/sharedFiles";
import { packOffers } from "./packOffers.svelte";

const ZIP = "zip";

const isZip = (file: LocalFile): boolean => extensionOf(file.name) === ZIP || file.type === PACK_MIME;

const isPack = async (file: LocalFile): Promise<boolean> =>
  isPackFile(file.name) || (isZip(file) && holdsManifest(new Uint8Array(await (await contentOf(file)).arrayBuffer())));

export const offerFiles = (files: LocalFile[]) => {
  for (const file of files) packOffers.offer(file.name, () => contentOf(file));
};

export const offerShared = (url: string, name: string) => packOffers.offerRemote(name, () => fetchShared(url), url);

export const takePacks = async (files: LocalFile[]): Promise<LocalFile[]> => {
  const rest: LocalFile[] = [];
  for (const file of files) {
    if (await isPack(file)) offerFiles([file]);
    else rest.push(file);
  }
  return rest;
};
