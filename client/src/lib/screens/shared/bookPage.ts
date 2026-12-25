const HTML_TYPE = "text/html";
const XHTML_TYPE = "application/xhtml+xml";
const SVG_TYPE = "image/svg+xml";
const XHTML = "http://www.w3.org/1999/xhtml";
const POLICY =
  "default-src 'none'; form-action 'none'; base-uri 'none'; img-src blob: data:; media-src blob: data:; font-src blob: data:; style-src blob: data: 'unsafe-inline'";
const ACTIVE = "script, template, iframe, frame, base, meta[http-equiv]";
const HANDLER = /^on/i;
const SCRIPT_URL = /^javascript:/i;
const IGNORED_IN_URLS = /[\u0000-\u0020]/g;

type PageType = typeof HTML_TYPE | typeof XHTML_TYPE;

/** A page read as XHTML or HTML, whatever type the book gives it. */
const parsed = async (url: string, page: Blob): Promise<[Document, PageType]> => {
  const parser = new DOMParser();
  const declared = page.type.split(";")[0];
  if (declared === SVG_TYPE) {
    return [parser.parseFromString(`<body style="margin: 0"><img src="${url}" alt="">`, HTML_TYPE), HTML_TYPE];
  }
  const source = await page.text();
  if (declared !== HTML_TYPE) {
    const strict = parser.parseFromString(source, XHTML_TYPE);
    const { localName, namespaceURI } = strict.documentElement;
    if (localName === "html" && namespaceURI === XHTML && !strict.querySelector("parsererror")) return [strict, XHTML_TYPE];
  }
  return [parser.parseFromString(source, HTML_TYPE), HTML_TYPE];
};

const disarm = (content: Document) => {
  for (const node of content.querySelectorAll(ACTIVE)) node.remove();
  for (const node of content.querySelectorAll("*")) {
    for (const attribute of [...node.attributes]) {
      const runs = HANDLER.test(attribute.localName) || SCRIPT_URL.test(attribute.value.replace(IGNORED_IN_URLS, ""));
      if (runs) node.removeAttributeNode(attribute);
    }
  }
};

const restrict = (content: Document) => {
  const policy = content.createElementNS(XHTML, "meta");
  policy.setAttribute("http-equiv", "Content-Security-Policy");
  policy.setAttribute("content", POLICY);
  const head = content.head ?? content.createElementNS(XHTML, "head");
  head.prepend(policy);
  content.documentElement.prepend(head);
};

/** The same page unable to run a script or to reach the network. */
export const sealedPage = async (url: string): Promise<string> => {
  const [content, type] = await parsed(url, await (await fetch(url)).blob());
  disarm(content);
  restrict(content);
  const root = content.documentElement;
  const text = type === HTML_TYPE ? `<!doctype html>${root.outerHTML}` : new XMLSerializer().serializeToString(root);
  return URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
};
