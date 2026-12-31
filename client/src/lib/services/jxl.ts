import { runWorker } from "./workerJob";

const CODESTREAM = [0xff, 0x0a];
const CONTAINER = [0, 0, 0, 0x0c, 0x4a, 0x58, 0x4c, 0x20];
const PICTURE_TYPE = "image/png";

export const JXL_HEAD_BYTES = CONTAINER.length;

export const isJxl = (head: Uint8Array): boolean =>
  [CODESTREAM, CONTAINER].some((mark) => mark.every((byte, index) => head[index] === byte));

/** A JPEG XL picture as one every webview draws. */
export const unpackJxl = async (file: ArrayBuffer): Promise<Blob> => {
  const worker = new Worker(new URL("./jxlWorker.ts", import.meta.url), { type: "module" });
  const picture = await runWorker<Uint8Array<ArrayBuffer> | null>(worker, file, [file]);
  if (!picture) throw new Error(PICTURE_TYPE);
  return new Blob([picture], { type: PICTURE_TYPE });
};
