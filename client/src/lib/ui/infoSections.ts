import { t } from "$lib/i18n/index.svelte";

export interface InfoLine {
  label: string;
  value: string;
}

export interface InfoSection {
  title: string;
  lines: InfoLine[];
}

export const line = (key: string, value: string | number | null | undefined): InfoLine[] =>
  value === null || value === undefined || value === "" ? [] : [{ label: t(key), value: String(value) }];

export const section = (key: string, lines: InfoLine[][]): InfoSection[] => {
  const flat = lines.flat();
  return flat.length ? [{ title: t(key), lines: flat }] : [];
};
