import { decodedText, HEAD_BYTES, kindOfContents, NUL, signedKind } from "$lib/data/fileContents";
import { hasKnownEnding, type FileKind, type PreviewKind } from "$lib/data/previewKind";
import { fetchFile } from "./mediaSource";

const MOST_BYTES = 20 * 1024 * 1024;
const HEAD_RANGE = { Range: `bytes=0-${HEAD_BYTES - 1}` };

export interface FileText {
  kind: PreviewKind | null;
  text: string;
  large?: boolean;
}

const joined = (chunks: Uint8Array[], size: number): Uint8Array => {
  const whole = new Uint8Array(size);
  let at = 0;
  for (const chunk of chunks) {
    whole.set(chunk, at);
    at += chunk.length;
  }
  return whole;
};

/** What a file about to be opened is by its first bytes, null when its name or they leave it open. */
export const kindAt = async (url: string, filename: string): Promise<FileKind | null> => {
  if (hasKnownEnding(filename)) return null;
  const response = await fetchFile(url, {}, HEAD_RANGE).catch(() => null);
  return response?.ok ? signedKind(new Uint8Array(await response.arrayBuffer()), filename) : null;
};

/** Reads a text file up to where it turns out to be something else or too large to show. */
export const readText = async (url: string, filename: string, signal: AbortSignal): Promise<FileText> => {
  const response = await fetchFile(url, { signal });
  if (!response.ok) throw new Error(String(response.status));
  const reader = response.body?.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  let judged = false;
  for (;;) {
    const step = await reader?.read();
    if (step?.value) {
      chunks.push(step.value);
      size += step.value.length;
    }
    const ended = !step || step.done;
    if (!judged && (ended || size >= HEAD_BYTES)) {
      judged = true;
      const kind = kindOfContents(joined(chunks, size), filename);
      if (kind !== "text") {
        void reader?.cancel();
        return { kind, text: "" };
      }
    }
    if (size > MOST_BYTES) {
      void reader?.cancel();
      return { kind: null, text: "", large: true };
    }
    if (!ended) continue;
    const text = decodedText(joined(chunks, size));
    return text.includes(NUL) ? { kind: null, text: "" } : { kind: "text", text };
  }
};
