export const runWorker = <Answer>(worker: Worker, job: unknown, transfer: Transferable[] = [], signal?: AbortSignal): Promise<Answer> =>
  new Promise<Answer>((resolve, reject) => {
    worker.onerror = ({ message }) => reject(new Error(message));
    worker.onmessage = ({ data }: MessageEvent<Answer>) => resolve(data);
    signal?.addEventListener("abort", () => reject(signal.reason), { once: true });
    worker.postMessage(job, transfer);
  }).finally(() => worker.terminate());
