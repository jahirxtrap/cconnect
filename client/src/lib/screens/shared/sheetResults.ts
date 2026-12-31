import { runWorker } from "$lib/services/workerJob";

export const missingResults = async (workbook: ArrayBuffer, signal: AbortSignal): Promise<ArrayBuffer | null> => {
  const worker = new Worker(new URL("./sheetResultsWorker.ts", import.meta.url), { type: "module" });
  const solved = await runWorker<Uint8Array<ArrayBuffer> | null>(worker, workbook, [], signal).catch(() => null);
  return solved?.buffer ?? null;
};
