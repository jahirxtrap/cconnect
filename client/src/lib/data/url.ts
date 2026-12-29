export const withQuery = (url: string, name: string, value: string | number) =>
  `${url}${url.includes("?") ? "&" : "?"}${name}=${encodeURIComponent(value)}`;

export const decoded = (text: string): string => {
  try {
    return decodeURIComponent(text);
  } catch {
    return text;
  }
};

const NAME_PARAMS = ["inner", "path"];

/** The path of the file a served address stands for, also when it travels in the query. */
export const servedPath = (url: string): string => {
  const { pathname, searchParams } = new URL(url, location.href);
  return NAME_PARAMS.map((name) => searchParams.get(name)).find(Boolean) ?? pathname;
};

const FALLBACK_MARK = "?fb=";

export const withFallback = (url: string, fallback: string | null | undefined) =>
  fallback ? `${url}${FALLBACK_MARK}${encodeURIComponent(fallback)}` : url;

export const withoutFallback = (url: string) => url.split(FALLBACK_MARK)[0];

export const fallbackOf = (url: string): string | null => {
  const encoded = url.split(FALLBACK_MARK)[1];
  return encoded ? decodeURIComponent(encoded) : null;
};

const REVISION_PARAM = "cb";
const REVISION_MARK = new RegExp(`[?&]${REVISION_PARAM}=\\d+$`);

export const revised = (url: string, revision: number) => (revision > 0 ? withQuery(url, REVISION_PARAM, revision) : url);

export const plainUrl = (url: string) => withoutFallback(url).replace(REVISION_MARK, "");
