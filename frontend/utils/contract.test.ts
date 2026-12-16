// The recorded stream below is also the sample the Python backend is tested against (backend/tests/test_stream_route.py).
// If the backend changes what it sends, one side fails until both agree again.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { applyEvent, emptyRun, type StreamEvent } from "./chat-state";
import { parseEvent, SseParser } from "./stream";

const sample = readFileSync(join(process.cwd(), "utils", "fixtures", "stream-sample.sse"), "utf-8");
const payloads = new SseParser().push(sample);

test("the recorded stream ends with DONE and every earlier message is an event we understand", () => {
  assert.equal(payloads.at(-1), "[DONE]");
  const unknown = payloads.slice(0, -1).filter((payload) => parseEvent(payload) === null);
  assert.deepEqual(unknown, []);
});

test("it starts with a message id and ends with finish", () => {
  const events = payloads.slice(0, -1).map((payload) => parseEvent(payload) as StreamEvent);
  assert.equal(events[0].type, "start");
  assert.ok((events[0] as { messageId?: string }).messageId);
  assert.equal(events.at(-1)?.type, "finish");
});

test("the status lines arrive in the order the backend made them, and the plan carries its steps", () => {
  const statuses = payloads
    .slice(0, -1)
    .map((payload) => parseEvent(payload) as StreamEvent)
    .flatMap((event) => (event.type === "data-status" && event.data.action !== "done" ? [event.data] : []));
  assert.deepEqual(statuses.map((status) => status.label), [
    "Planning…", "Plan ready: 2 steps", "Working on step 1 of 2", "Reading your documents…", "Fixing an issue…", "Writing the answer…",
  ]);
  assert.deepEqual(statuses[1].steps, ["Find the notes", "Summarise them"]);
  assert.deepEqual([statuses[2].step, statuses[2].total], [1, 2]);
  assert.equal(statuses[3].name, "search_workspace_documents");
});

test("running the whole stream through the reducer gives the full answer and a clean screen", () => {
  let run = emptyRun();
  const seenWhileRunning: (string | undefined)[] = [];
  for (const payload of payloads.slice(0, -1)) {
    run = applyEvent(run, parseEvent(payload) as StreamEvent);
    seenWhileRunning.push(run.status?.label);
  }
  assert.equal(run.text, "The notes say வணக்கம் ✓");
  assert.equal(run.status, null);
  assert.equal(run.error, null);
  assert.equal(run.finished, true);
  assert.ok(seenWhileRunning.includes("Reading your documents…")); // a badge really was on screen at some point
});