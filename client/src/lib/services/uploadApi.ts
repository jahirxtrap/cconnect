import { encodePath, hasSteps } from "$lib/data/paths";
import { DeviceFile, type LocalFile, type UploadAnswer } from "$lib/platform/deviceFile";
import { authHeadersOf, backend, baseUrlOf, type Profile } from "./backend.svelte";
import type { ClashPolicy } from "./sharedApi";

export const UPLOAD_DIR = "uploads";
const OK_MIN = 200;
const OK_MAX = 299;

interface Uploaded {
  path: string;
  file: string;
}

export interface UploadTarget {
  key: string;
  url: (path: string, policy: ClashPolicy) => string;
  headers: () => Record<string, string>;
}

export const sharedUploads = (profile: Profile = backend.active): UploadTarget => ({
  key: `shared|${profile?.id ?? ""}`,
  url: (path, policy) => `${baseUrlOf(profile)}/shared/${encodePath(path)}?policy=${policy}`,
  headers: () => authHeadersOf(profile),
});

export const uploadAttachment = async (
  file: LocalFile,
  onProgress: (value: number) => void,
  profile: Profile = backend.active,
  path = `${UPLOAD_DIR}/${file.name}`,
  signal?: AbortSignal,
  policy: ClashPolicy = "keep",
): Promise<string | null> => (await uploadFile(file, onProgress, sharedUploads(profile), path, signal, policy))?.path ?? null;

export const uploadForTerminal = async (file: LocalFile, profile: Profile, dir = UPLOAD_DIR): Promise<string | null> =>
  (await uploadFile(file, () => {}, sharedUploads(profile), `${dir}/${file.name}`))?.file ?? null;

const sendFile = (
  file: File,
  url: string,
  headers: Record<string, string>,
  onProgress: (value: number) => void,
  signal?: AbortSignal,
): Promise<UploadAnswer | null> =>
  new Promise((resolve) => {
    const request = new XMLHttpRequest();
    request.open("PUT", url);
    for (const [header, value] of Object.entries(headers)) request.setRequestHeader(header, value);
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    request.onload = () => resolve({ status: request.status, body: request.responseText });
    request.onerror = () => resolve(null);
    request.onabort = () => resolve(null);
    signal?.addEventListener("abort", () => request.abort(), { once: true });
    request.send(file);
  });

export const uploadFile = async (
  file: LocalFile,
  onProgress: (value: number) => void,
  target: UploadTarget,
  path: string,
  signal?: AbortSignal,
  policy: ClashPolicy = "keep",
): Promise<Uploaded | null> => {
  if (hasSteps(path)) return null;
  const url = target.url(path, policy);
  const answer = await (file instanceof DeviceFile
    ? file.send(url, target.headers(), onProgress, signal)
    : sendFile(file, url, target.headers(), onProgress, signal));
  if (!answer || answer.status < OK_MIN || answer.status > OK_MAX) return null;
  try {
    const envelope = JSON.parse(answer.body) as { data?: Partial<Uploaded> };
    onProgress(1);
    const { path: saved, file: located } = envelope.data ?? {};
    return saved ? { path: saved, file: located ?? saved } : null;
  } catch {
    return null;
  }
};
