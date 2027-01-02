import { convertFileSrc, invoke } from "@tauri-apps/api/core";
import { fromAction } from "svelte/attachments";
import { withHead } from "$lib/data/htmlHead";
import { isTauri } from "$lib/platform";
import frameScript from "../../../../backend/core/scripts/page_frame.js?raw";
import { backend, baseUrlOf } from "./backend.svelte";
import { createHttp } from "./http";
import { fetchBlob, showInFrame, sourceAction, type SourceOptions } from "./mediaSource";
import { fileHeaders, projectFileOf, projectFolderUrl } from "./projectFilesApi";
import { relativeFromUrl, sharedFolderUrl } from "./sharedApi";

interface PageOptions extends SourceOptions {
  name: string;
  transform?: (file: Blob) => Promise<Blob>;
}

interface Page {
  src: string;
  sandbox: string;
  close: () => void;
}

const SCHEME = "preview";
const ENCLOSED = "allow-scripts allow-forms allow-modals allow-downloads";
const ISOLATED = `${ENCLOSED} allow-popups allow-popups-to-escape-sandbox`;
const OWN_ORIGIN = `${ISOLATED} allow-same-origin`;
export const HTML_TYPE = "text/html;charset=utf-8";

export const pageSandbox = ISOLATED;

const pageHtml = async (url: string, options: PageOptions) => {
  const file = await fetchBlob(url);
  return (options.transform ? await options.transform(file) : file).text();
};

const servedPage = async (url: string, name: string, html: string): Promise<Page | null> => {
  const profile = backend.profileOf(url);
  const shared = relativeFromUrl(url, profile);
  const source = shared === null ? projectFileOf(url, profile) : { path: shared, shared: true };
  if (!source) return null;
  const http = createHttp(
    () => profile,
    () => fileHeaders(url, profile),
  );
  const opened = await http.post<{ id: string }>("/pages", { entry: name, html, ...source });
  if (!opened?.id) return null;
  const route = `/pages/${encodeURIComponent(opened.id)}`;
  return {
    src: `${baseUrlOf(profile)}${route}/${encodeURIComponent(name)}`,
    sandbox: OWN_ORIGIN,
    close: () => void http.delete(route),
  };
};

const previewPage = async (url: string, name: string, html: string): Promise<Page> => {
  const id = crypto.randomUUID();
  const entry = encodeURIComponent(name);
  const profile = backend.profileOf(url);
  const assets = projectFolderUrl(url, profile) ?? sharedFolderUrl(url, profile) ?? "";
  await invoke("preview_open", { id, entry, html, assets, headers: fileHeaders(url, profile) });
  return {
    src: `${convertFileSrc("", SCHEME)}${id}/${entry}`,
    sandbox: OWN_ORIGIN,
    close: () => void invoke("preview_close", { id }).catch(() => undefined),
  };
};

const blobPage = (html: string): Page => {
  const src = URL.createObjectURL(new Blob([html], { type: HTML_TYPE }));
  return { src, sandbox: ENCLOSED, close: () => URL.revokeObjectURL(src) };
};

const register = async (url: string, options: PageOptions): Promise<Page> => {
  const html = await pageHtml(url, options);
  const served = await servedPage(url, options.name, html);
  if (served) return served;
  const framed = withHead(html, `<script>${frameScript}</script>`);
  return isTauri ? previewPage(url, options.name, framed) : blobPage(framed);
};

const holdPage = (node: HTMLIFrameElement, options: PageOptions) =>
  sourceAction(
    options,
    register,
    (page) => {
      node.setAttribute("sandbox", page.sandbox);
      return showInFrame(node, page.src);
    },
    (page) => page.close(),
  );

export const pageSrc = (options: () => PageOptions) => fromAction(holdPage, options);
