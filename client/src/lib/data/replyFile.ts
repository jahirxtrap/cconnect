import { backend, baseUrlOf, servedBy, sharedRootOf, type Profile } from "$lib/services/backend.svelte";
import { withoutFallback } from "./url";

export interface ReplyFile {
  url: string;
  name: string;
}

const LINK = /^\[(.+)\]\((\S+)\)$/;
const PARENTHESES = /[()]/g;

const encoded = (character: string) => `%${character.charCodeAt(0).toString(16)}`;

const addressOf = (url: string, profile: Profile): string => {
  const bare = withoutFallback(url);
  const scheme = backend.schemeOf(profile);
  const root = sharedRootOf(profile);
  if (scheme && bare.startsWith(`${root}/`)) return `${scheme}${bare.slice(root.length)}`;
  return servedBy(bare, profile) ? bare.slice(baseUrlOf(profile).length) : bare;
};

export const partOfFile = ({ url, name }: ReplyFile, profile: Profile): string =>
  `[${name}](${addressOf(url, profile).replace(PARENTHESES, encoded)})`;

export const fileOfPart = (part: string | null, profile: Profile): ReplyFile | null => {
  const [, name, address] = (part && LINK.exec(part)) || [];
  if (address?.startsWith("/")) return { name, url: `${baseUrlOf(profile)}${address}` };
  return address?.includes("://") ? { name, url: backend.resolveShared(address, profile) } : null;
};

export const sameFile = (url: string, file: ReplyFile, profile: Profile): boolean =>
  partOfFile({ url, name: file.name }, profile) === partOfFile(file, profile);
