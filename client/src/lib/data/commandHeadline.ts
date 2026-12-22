const WORD = String.raw`(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^\s;&|<>()"'\\])+`;
const ENDS = String.raw`[ \t]*(?:&&|;|\n)`;

const PREPARES = [
  String.raw`(?:cd|pushd|Set-Location|Push-Location)(?:[ \t]+${WORD})+`,
  String.raw`export(?:[ \t]+\w+=(?:${WORD})?)+`,
  String.raw`set[ \t]+[-+]${WORD}(?:[ \t]+${WORD})*`,
  String.raw`\$(?:env:)?\w+[ \t]*=[ \t]*${WORD}`,
].join("|");

const PREPARATION = new RegExp(String.raw`^(?:(?:${PREPARES})${ENDS}|\w+=(?:${WORD})?(?:${ENDS}|[ \t]))\s*`);
const PROGRAM = new RegExp(String.raw`^(?:&[ \t]*)?(${WORD})`);
const ROOTED = /^(?:[~.$%][^\\/]*|[A-Za-z]:|[\\/]{1,2}[^\\/]+)[\\/]/;
const FOLDERS = /^.*[\\/](?=[^\\/\s])/;

const programName = (word: string): string | null => {
  const path = word.replace(/["']/g, "");
  return ROOTED.test(path) ? path.replace(FOLDERS, "").replace(/\.exe$/i, "") : null;
};

/** What a shell command runs, past the steps that only prepare it and the folders its program is in. */
export const commandHeadline = (command: string): string => {
  let runs = command.trim();
  for (let rest = runs.replace(PREPARATION, ""); rest && rest !== runs; rest = runs.replace(PREPARATION, "")) runs = rest;
  const line = runs.split("\n", 1)[0].trim();
  return line.replace(PROGRAM, (whole, word: string) => programName(word) ?? whole);
};
