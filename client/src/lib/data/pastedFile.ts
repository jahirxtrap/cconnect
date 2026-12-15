const GENERIC = /^image\.[a-z0-9]+$/i;
const ID_DIGITS = 20;

const randomId = () => {
  const digits = new Uint8Array(ID_DIGITS);
  crypto.getRandomValues(digits);
  return Array.from(digits, (value) => value % 10).join("").replace(/^0+/, "1");
};

const extensionOf = (file: File) => {
  const fromName = file.name.split(".").pop();
  if (fromName && fromName !== file.name) return fromName.toLowerCase();
  return file.type.split("/").pop()?.toLowerCase() || "png";
};

export const uniqueName = (prefix: string, extension: string) => `${prefix}-${randomId()}.${extension}`;

export const pastedName = (file: File): File =>
  GENERIC.test(file.name) ? new File([file], uniqueName("pasted", extensionOf(file)), { type: file.type }) : file;

export const clipboardFiles = (data: DataTransfer | null): File[] => {
  const files = Array.from(data?.files ?? []);
  const found = files.length
    ? files
    : Array.from(data?.items ?? [])
        .filter((item) => item.kind === "file")
        .map((item) => item.getAsFile())
        .filter((file): file is File => file !== null);
  return found.map(pastedName);
};
