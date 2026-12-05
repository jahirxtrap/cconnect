const BLOCK = /\n{0,2}<pasted_content id="([0-9a-f]{4})">\n([\s\S]*?)\n<\/pasted_content id="\1">\n{0,2}/g;

export const unwrapPastes = (text: string): string => {
  const unwrapped = text.replace(BLOCK, (_, _id: string, body: string) => `\n\n${body}\n\n`);
  return unwrapped === text ? text : unwrapped.trim();
};
