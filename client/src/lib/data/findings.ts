import { list, number, text, type Wire } from "./wire";

export interface Finding {
  file: string | null;
  line: number | null;
  summary: string;
  scenario: string | null;
  severity: string | null;
  verdict: string | null;
  outcome: string | null;
}

export const findingsOf = (raw: Wire): Finding[] | null =>
  Array.isArray(raw.findings)
    ? list(raw, "findings").map((item) => ({
        file: text(item, "file"),
        line: number(item, "line"),
        summary: text(item, "summary") ?? "",
        scenario: text(item, "failure_scenario"),
        severity: text(item, "severity"),
        verdict: text(item, "verdict"),
        outcome: text(item, "outcome"),
      }))
    : null;
