const CHUNK = 0x8000;

export const decodeBase64 = (text: string): Uint8Array<ArrayBuffer> =>
  Uint8Array.from(atob(text), (char) => char.charCodeAt(0));

export const dataUrlBlob = (url: string): Blob | null => {
  const comma = url.indexOf(",");
  if (!url.startsWith("data:") || comma < 0) return null;
  const header = url.slice("data:".length, comma);
  try {
    const payload = decodeURIComponent(url.slice(comma + 1));
    const bytes = header.toLowerCase().endsWith(";base64") ? decodeBase64(payload) : new TextEncoder().encode(payload);
    return new Blob([bytes], { type: header.split(";")[0] || "text/plain" });
  } catch {
    return null;
  }
};

export const encodeBase64 = (bytes: Uint8Array): string => {
  let text = "";
  for (let start = 0; start < bytes.length; start += CHUNK) {
    text += String.fromCharCode(...bytes.subarray(start, start + CHUNK));
  }
  return btoa(text);
};

export const blobBase64 = async (blob: Blob): Promise<string> => encodeBase64(new Uint8Array(await blob.arrayBuffer()));
