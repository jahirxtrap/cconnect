import { DeviceFile, type LocalFile } from "$lib/platform/deviceFile";

const GENERIC = /^image\.[a-z0-9]+$/i;
const ID_DIGITS = 20;

const randomId = () => {
  const digits = new Uint8Array(ID_DIGITS);
  crypto.getRandomValues(digits);
  return Array.from(digits, (value) => value % 10).join("").replace(/^0+/, "1");
};

const carried = new WeakMap<DataTransfer, LocalFile[]>();

export const carryFiles = (data: DataTransfer, files: LocalFile[]) => carried.set(data, files);

const extensionOf = (file: LocalFile) => {
  const fromName = file.name.split(".").pop();
  if (fromName && fromName !== file.name) return fromName.toLowerCase();
  return file.type.split("/").pop()?.toLowerCase() || "png";
};

export const uniqueName = (prefix: string, extension: string) => `${prefix}-${randomId()}.${extension}`;

export const pastedName = (file: LocalFile): LocalFile => {
  if (!GENERIC.test(file.name)) return file;
  const name = uniqueName("pasted", extensionOf(file));
  return file instanceof DeviceFile ? file.renamed(name) : new File([file], name, { type: file.type });
};

export const clipboardFiles = (data: DataTransfer | null): LocalFile[] => {
  const files: LocalFile[] = (data && carried.get(data)) ?? Array.from(data?.files ?? []);
  const found = files.length
    ? files
    : Array.from(data?.items ?? [])
        .filter((item) => item.kind === "file")
        .map((item) => item.getAsFile())
        .filter((file): file is File => file !== null);
  return found.map(pastedName);
};
