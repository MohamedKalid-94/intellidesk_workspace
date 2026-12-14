export type HealthResult = { ok: boolean; message: string; attempts: number };

type Options = {
  fetchImpl?: typeof fetch;
  attempts?: number; // how many times to try in total
  timeoutMs?: number; // how long to wait for each try
  delayMs?: number; // pause between tries
  onWaking?: (attempt: number) => void; // called after a failed try that will be retried
  sleep?: (ms: number) => Promise<void>;
  signal?: AbortSignal; // lets the caller stop waiting, for example when the page is closed
};

const pause = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/** Ask the backend if it is healthy, patiently. A free-tier server can take about a minute to wake up. */
export async function waitForBackend(url: string, options: Options = {}): Promise<HealthResult> {
  const {
    fetchImpl = fetch,
    attempts = 8,
    timeoutMs = 8000,
    delayMs = 3000,
    onWaking,
    sleep = pause,
    signal,
  } = options;

  let lastProblem = "could not connect";
  let tried = 0;

  for (let attempt = 1; attempt <= attempts; attempt++) {
    if (signal?.aborted) break;
    tried = attempt;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const stop = () => controller.abort();
    signal?.addEventListener("abort", stop, { once: true });

    try {
      const response = await fetchImpl(url, { cache: "no-store", signal: controller.signal });
      if (response.ok) {
        const data = await response.json();
        return { ok: true, message: `${data.service} is ${data.status}`, attempts: attempt };
      }
      lastProblem = `HTTP ${response.status}`;
      if (response.status < 500) break; // waiting will not fix a 4xx
    } catch (error) {
      const aborted = (error as { name?: string } | null)?.name === "AbortError";
      lastProblem = aborted ? "timed out" : "could not connect";
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener("abort", stop);
    }

    if (attempt < attempts) {
      onWaking?.(attempt);
      await sleep(delayMs);
    }
  }

  return { ok: false, message: lastProblem, attempts: tried };
}