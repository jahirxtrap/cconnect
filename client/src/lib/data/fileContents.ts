import contents from "../../../../backend/core/files/contents.json";
import { extensionOf } from "./paths";
import { isUnsure, toFileKind, viewedKind, type FileKind, type PreviewKind } from "./previewKind";

export const HEAD_BYTES = 4096;

export const NUL = "\0";

const REPLACED = "\ufffd";
const WIDE_MARK = /^(?:\xff\xfe|\xfe\xff)/;
const BIG_ENDIAN = /^\xfe\xff/;
const FOREIGN = /[^\0-\x7f\ufffd]/g;

const SIGNATURES = contents.signatures.map(({ kind, mark, extension }) => ({
  kind: toFileKind(kind),
  mark: new RegExp(mark),
  extension,
}));

const signsOf = (head: Uint8Array): string => String.fromCharCode(...head);

/** What the first bytes of a file say it is when its name does not, null when they say nothing. */
export const signedKind = (head: Uint8Array, filename: string): FileKind | null => {
  if (!isUnsure(filename)) return null;
  const signs = signsOf(head.subarray(0, HEAD_BYTES));
  const extension = extensionOf(filename);
  return SIGNATURES.find((sign) => (sign.extension ?? extension) === extension && sign.mark.test(signs))?.kind ?? null;
};

/** How the first bytes of a file say it is shown, null when nothing here shows it. */
export const kindOfContents = (head: Uint8Array, filename: string): PreviewKind | null => {
  const told = signedKind(head, filename);
  if (told) return viewedKind(told);
  const signs = signsOf(head.subarray(0, HEAD_BYTES));
  return signs.includes(NUL) && !WIDE_MARK.test(signs) ? null : "text";
};

/** The words of a text file, whichever of the usual encodings it was saved with. */
export const decodedText = (bytes: Uint8Array): string => {
  const signs = signsOf(bytes.subarray(0, 2));
  if (WIDE_MARK.test(signs)) return new TextDecoder(BIG_ENDIAN.test(signs) ? "utf-16be" : "utf-16le").decode(bytes);
  const text = new TextDecoder().decode(bytes);
  const broken = text.split(REPLACED).length - 1;
  return broken > (text.match(FOREIGN)?.length ?? 0) ? new TextDecoder("windows-1252").decode(bytes) : text;
};
