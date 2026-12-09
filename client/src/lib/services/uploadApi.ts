import { authHeadersOf, backend, baseUrlOf, type Profile } from "./backend.svelte";
import { encodePath, type ClashPolicy } from "./sharedApi";

export const UPLOAD_DIR = "uploads";
const OK_MIN = 200;
const OK_MAX = 299;

interface Uploaded {
  path: string;
  file: string;
}

export const uploadAttachment = async (
  file: File,
  onProgress: (value: number) => void,
  profile: Profile = backend.active,
  path = `${UPLOAD_DIR}/${file.name}`,
  signal?: AbortSignal,
  policy: ClashPolicy = "keep",
): Promise<string | null> => (await uploadShared(file, onProgress, profile, path, signal, policy))?.path ?? null;

export const uploadForTerminal = async (file: File, profile: Profile, dir = UPLOAD_DIR): Promise<string | null> =>
  (await uploadShared(file, () => {}, profile, `${dir}/${file.name}`))?.file ?? null;

const uploadShared = (
  file: File,
  onProgress: (value: number) => void,
  profile: Profile,
  path: string,
  signal?: AbortSignal,
  policy: ClashPolicy = "keep",
): Promise<Uploaded | null> =>
  new Promise((resolve) => {
    const request = new XMLHttpRequest();
    request.open("PUT", `${baseUrlOf(profile)}/shared/${encodePath(path)}?policy=${policy}`);
    for (const [header, value] of Object.entries(authHeadersOf(profile))) request.setRequestHeader(header, value);
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    request.onload = () => {
      if (request.status < OK_MIN || request.status > OK_MAX) return resolve(null);
      try {
        const envelope = JSON.parse(request.responseText) as { data?: Partial<Uploaded> };
        onProgress(1);
        const { path: saved, file: located } = envelope.data ?? {};
        resolve(saved ? { path: saved, file: located ?? saved } : null);
      } catch {
        resolve(null);
      }
    };
    request.onerror = () => resolve(null);
    request.onabort = () => resolve(null);
    signal?.addEventListener("abort", () => request.abort(), { once: true });
    request.send(file);
  });
