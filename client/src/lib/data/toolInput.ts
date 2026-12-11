const FIELD_PREFIX = /^([\w-]+):\s*/;
const PATH_FIELDS = new Set(["file_path", "path", "notebook_path"]);

export interface ToolHeadline {
  text: string;
  path: boolean;
}

export const toolHeadline = (input: string): ToolHeadline => {
  const first = input.split("\n").find((line) => line.trim()) ?? "";
  return { text: first.replace(FIELD_PREFIX, ""), path: PATH_FIELDS.has(first.match(FIELD_PREFIX)?.[1] ?? "") };
};
