const ANCHORS = [/<head\b[^>]*>/i, /<!doctype[^>]*>/i];

export const withHead = (html: string, added: string): string => {
  const anchor = ANCHORS.map((pattern) => html.match(pattern)).find((match) => match !== null);
  const at = anchor ? anchor.index! + anchor[0].length : 0;
  return html.slice(0, at) + added + html.slice(at);
};
