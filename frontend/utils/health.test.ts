import assert from "node:assert/strict";
import { test } from "node:test";

import { waitForBackend } from "./health";

const URL = "http://backend.test/health";
const fast = { delayMs: 0, sleep: async () => {} };
const asFetch = (fn: unknown) => fn as typeof fetch;
const healthy = () => new Response(JSON.stringify({ status: "ok", service: "intellidesk-backend" }), { status: 200 });

test("answers on the first try without announcing a wait", async () => {
  let waking = 0;
  const result = await waitForBackend(URL, { ...fast, fetchImpl: asFetch(async () => healthy()), onWaking: () => waking++ });
  assert.deepEqual(result, { ok: true, message: "intellidesk-backend is ok", attempts: 1 });
  assert.equal(waking, 0);
});

test("keeps trying while a sleeping server wakes up", async () => {
  let calls = 0;
  const wakingAttempts: number[] = [];
  const flaky = async () => {
    calls++;
    if (calls < 3) throw new TypeError("fetch failed");
    return healthy();
  };
  const result = await waitForBackend(URL, { ...fast, fetchImpl: asFetch(flaky), onWaking: (n) => wakingAttempts.push(n) });
  assert.equal(result.ok, true);
  assert.equal(result.attempts, 3);
  assert.deepEqual(wakingAttempts, [1, 2]);
});

test("gives up after the last attempt and says it timed out", async () => {
  const hangs = (_url: unknown, init?: RequestInit) =>
    new Promise((_resolve, reject) => {
      init?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
    });
  const result = await waitForBackend(URL, { ...fast, fetchImpl: asFetch(hangs), attempts: 2, timeoutMs: 20 });
  assert.deepEqual(result, { ok: false, message: "timed out", attempts: 2 });
});

test("retries a 503 from a server that is still starting", async () => {
  let calls = 0;
  const starting = async () => (++calls < 2 ? new Response("", { status: 503 }) : healthy());
  const result = await waitForBackend(URL, { ...fast, fetchImpl: asFetch(starting) });
  assert.equal(result.ok, true);
  assert.equal(result.attempts, 2);
});

test("does not wait on a 404, because waiting will not fix it", async () => {
  let calls = 0;
  const wrongUrl = async () => {
    calls++;
    return new Response("", { status: 404 });
  };
  const result = await waitForBackend(URL, { ...fast, fetchImpl: asFetch(wrongUrl) });
  assert.deepEqual(result, { ok: false, message: "HTTP 404", attempts: 1 });
  assert.equal(calls, 1);
});

test("reports the last problem when every try fails", async () => {
  const down = async () => new Response("", { status: 503 });
  const result = await waitForBackend(URL, { ...fast, fetchImpl: asFetch(down), attempts: 3 });
  assert.deepEqual(result, { ok: false, message: "HTTP 503", attempts: 3 });
});

test("stops trying when the caller says stop", async () => {
  const controller = new AbortController();
  let calls = 0;
  const down = async () => {
    calls++;
    throw new TypeError("fetch failed");
  };
  const result = await waitForBackend(URL, {
    ...fast,
    fetchImpl: asFetch(down),
    signal: controller.signal,
    onWaking: () => controller.abort(),
  });
  assert.equal(calls, 1);
  assert.equal(result.ok, false);
  assert.equal(result.attempts, 1);
});