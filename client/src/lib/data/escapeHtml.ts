const ESCAPES: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
const SPECIAL = /[&<>"]/g;

export const escapeHtml = (text: string): string => text.replace(SPECIAL, (char) => ESCAPES[char]);
