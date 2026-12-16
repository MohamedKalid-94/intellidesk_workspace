import assert from "node:assert/strict";
import { test } from "node:test";
import { applyEvent, emptyRun, type StreamEvent } from "./chat-state";

const delta = (text: string): StreamEvent => ({ type: "text-delta", id: "t", delta: text });
const status = (action: string, label?: string): StreamEvent => ({ type: "data-status", data: { action, label } });

test("text pieces are added up in order", () => {
  let run = emptyRun();
  for (const piece of ["Hel", "lo ", "there"]) run = applyEvent(run, delta(piece));
  assert.equal(run.text, "Hello there");
});

test("a status is shown, replaced by the next one, and cleared by done", () => {
  let run = applyEvent(emptyRun(), status("node", "Planning…"));
  assert.equal(run.status?.label, "Planning…");
  run = applyEvent(run, status("tool_call", "Searching the web…"));
  assert.equal(run.status?.label, "Searching the web…");
  run = applyEvent(run, status("done"));
  assert.equal(run.status, null);
});

test("the first words of the answer remove the status line", () => {
  let run = applyEvent(emptyRun(), status("node", "Writing the answer…"));
  run = applyEvent(run, delta("The"));
  assert.equal(run.status, null);
  assert.equal(run.text, "The");
});

test("an error is kept, clears the status, and leaves the text written so far", () => {
  let run = applyEvent(emptyRun(), delta("Partial "));
  run = applyEvent(run, status("node", "Working…"));
  run = applyEvent(run, { type: "error", errorText: "Something went wrong." });
  assert.deepEqual(run, { text: "Partial ", status: null, error: "Something went wrong.", finished: false });
});

test("finish marks the run done and clears the status", () => {
  const run = applyEvent(applyEvent(emptyRun(), status("node", "x")), { type: "finish" });
  assert.equal(run.finished, true);
  assert.equal(run.status, null);
});

test("start, text-start and text-end change nothing", () => {
  let run = applyEvent(emptyRun(), delta("a"));
  for (const event of [{ type: "start" }, { type: "text-start", id: "t" }, { type: "text-end", id: "t" }] as StreamEvent[]) {
    run = applyEvent(run, event);
  }
  assert.equal(run.text, "a");
});