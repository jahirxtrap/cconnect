const FIELD_PREFIX = /^([\w-]+):\s*/;
const PATH_FIELDS = new Set(["file_path", "path", "notebook_path"]);
const DESCRIPTION = "description: ";

export const SHELL_TOOLS = new Set(["Bash", "PowerShell", "Execute"]);

export interface ToolHeadline {
  text: string;
  path: boolean;
}

const described = (input: string): string =>
  input.split("\n").findLast((line) => line.startsWith(DESCRIPTION))?.slice(DESCRIPTION.length).trim() ?? "";

export const toolHeadline = (input: string, name: string | null = null): ToolHeadline => {
  const description = name && SHELL_TOOLS.has(name) ? described(input) : "";
  if (description) return { text: description, path: false };
  const first = input.split("\n").find((line) => line.trim()) ?? "";
  return { text: first.replace(FIELD_PREFIX, ""), path: PATH_FIELDS.has(first.match(FIELD_PREFIX)?.[1] ?? "") };
};
