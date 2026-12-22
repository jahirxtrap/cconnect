import { commandHeadline } from "./commandHeadline";

const FIELD_PREFIX = /^([\w-]+):\s*/;
const COMMAND_FIELD = /^command: /m;
const TRAILING_FIELDS = /(?:\n[\w-]+: [^\n]*)+$/;
const PATH_FIELDS = new Set(["file_path", "path", "notebook_path"]);
const DESCRIPTION = "description: ";

export const SHELL_TOOLS = new Set(["Bash", "PowerShell", "Execute"]);

export interface ToolHeadline {
  text: string;
  path: boolean;
}

const described = (input: string): string =>
  input.split("\n").findLast((line) => line.startsWith(DESCRIPTION))?.slice(DESCRIPTION.length).trim() ?? "";

const commandOf = (input: string): string => {
  const at = input.search(COMMAND_FIELD);
  return (at < 0 ? input : input.slice(at)).replace(FIELD_PREFIX, "").replace(TRAILING_FIELDS, "");
};

export const toolHeadline = (input: string, name: string | null = null): ToolHeadline => {
  if (name && SHELL_TOOLS.has(name)) return { text: described(input) || commandHeadline(commandOf(input)), path: false };
  const first = input.split("\n").find((line) => line.trim()) ?? "";
  return { text: first.replace(FIELD_PREFIX, ""), path: PATH_FIELDS.has(first.match(FIELD_PREFIX)?.[1] ?? "") };
};
