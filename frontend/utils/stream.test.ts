import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import type { StreamEvent } from "./chat-state";
import { friendlyHttpError, parseEvent, SseParser, StreamHttpError, streamEvents } from "./stream";

const encoder = new TextEncoder();
const URL_UNDER_TEST = "http://localhost:8000/api/chat/stream";

/** A response body that delivers the given pieces one at a time, and records whether it was closed early. */
function bodyOf(pieces: Uint8Array[], state: { cancelled: boolean } = { cancelled: false }) {
  let index = 0;
  return new ReadableStream<Uint8Array>({
    pull(controller) {
      if (index < pieces.length) controller.enqueue(pieces[index++]);
      else controller.close();
    },
    cancel() {
      state.cancelled = true;
    },
  });
}

const respondWith = (body: ReadableStream<Uint8Array>) => (async () => new Response(body, { status: 200 })) as typeof fetch;
const text = (value: string) => [encoder.encode(value)];
const sse = (...events: object[]) => events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join("");

async function collect(source: AsyncGenerator<StreamEvent>) {
  const events: StreamEvent[] = [];
  for await (const event of source) events.push(event);
  return events;
}

// ---- the parser ----
test("two complete messages in one piece are both found", () => {
  assert.deepEqual(new SseParser().push("data: one\n\ndata: two\n\n"), ["one", "two"]);
});

test("a message split across pieces is held until it is complete", () => {
  const parser = new SseParser();
  assert.deepEqual(parser.push("data: hel"), []);
  assert.deepEqual(parser.push("lo\n"), []);
  assert.deepEqual(parser.push("\ndata: next\n\n"), ["hello", "next"]);
});

test("Windows line endings work, even when the pair is split between pieces", () => {
  const parser = new SseParser();
  assert.deepEqual(parser.push("data: a\r"), []);
  assert.deepEqual(parser.push("\n\r\ndata: b\r\n\r\n"), ["a", "b"]);
});

test("comments (keep-alives) are ignored, and a missing space after the colon is fine", () => {
  assert.deepEqual(new SseParser().push(": keep-alive\n\ndata:no-space\n\n: note\ndata: with\n\n"), ["no-space", "with"]);
});

test("several data lines in one message are joined with a newline", () => {
  assert.deepEqual(new SseParser().push("data: line one\ndata: line two\n\n"), ["line one\nline two"]);
});

// ---- understanding one message ----
test("every kind of event the backend sends is understood", () => {
  for (const event of [
    { type: "start", messageId: "m" }, { type: "text-start", id: "t" }, { type: "text-delta", id: "t", delta: "x" },
    { type: "text-end", id: "t" }, { type: "data-status", data: { action: "node", label: "Planning…" }, transient: true },
    { type: "error", errorText: "no" }, { type: "finish" },
  ]) {
    assert.deepEqual(parseEvent(JSON.stringify(event)), event);
  }
});

test("anything else is ignored instead of breaking the chat", () => {
  for (const payload of ["[DONE]", "not json", "{}", '{"type": 5}', '{"type": "something-new"}', "null"]) {
    assert.equal(parseEvent(payload), null);
  }
});

// ---- reading a whole response ----
const SAMPLE = readFileSync(join(process.cwd(), "utils", "fixtures", "stream-sample.sse"));

test("a response read one byte at a time gives the same events, with non-English text intact", async () => {
  const bytes = Array.from(SAMPLE, (byte) => new Uint8Array([byte])); // splits every multi-byte character
  const slow = await collect(streamEvents({ url: URL_UNDER_TEST, token: "t", text: "hi", fetchImpl: respondWith(bodyOf(bytes)) }));
  const whole = await collect(streamEvents({ url: URL_UNDER_TEST, token: "t", text: "hi", fetchImpl: respondWith(bodyOf([new Uint8Array(SAMPLE)])) }));
  assert.deepEqual(slow, whole);
  const words = slow.filter((e) => e.type === "text-delta").map((e) => (e as { delta: string }).delta).join("");
  assert.equal(words, "The notes say வணக்கம் ✓");
});

test("the request carries the token, the message and the project", async () => {
  let seen: { url: string; init: RequestInit } | undefined;
  const fetchImpl = (async (url: string, init: RequestInit) => {
    seen = { url, init };
    return new Response(bodyOf(text("data: [DONE]\n\n")), { status: 200 });
  }) as unknown as typeof fetch;

  await collect(streamEvents({ url: URL_UNDER_TEST, token: "TOKEN-1", text: "Hello", projectId: "P1", fetchImpl }));

  assert.equal(seen?.url, URL_UNDER_TEST);
  assert.equal(seen?.init.method, "POST");
  assert.deepEqual(seen?.init.headers, { "Content-Type": "application/json", Authorization: "Bearer TOKEN-1" });
  assert.deepEqual(JSON.parse(seen?.init.body as string), {
    messages: [{ role: "user", parts: [{ type: "text", text: "Hello" }] }],
    projectId: "P1",
  });
});

test("without a project, no project field is sent", async () => {
  let body = "";
  const fetchImpl = (async (_url: string, init: RequestInit) => {
    body = init.body as string;
    return new Response(bodyOf(text("data: [DONE]\n\n")), { status: 200 });
  }) as unknown as typeof fetch;
  await collect(streamEvents({ url: URL_UNDER_TEST, token: "t", text: "Hi", fetchImpl }));
  assert.equal("projectId" in JSON.parse(body), false);
});

test("unknown or broken messages are skipped and the rest still arrive", async () => {
  const wire = sse({ type: "start" }) + "data: {broken\n\n" + sse({ type: "something-new" }) + sse({ type: "finish" });
  const events = await collect(streamEvents({ url: URL_UNDER_TEST, token: "t", text: "Hi", fetchImpl: respondWith(bodyOf(text(wire))) }));
  assert.deepEqual(events.map((e) => e.type), ["start", "finish"]);
});

test("DONE ends the stream, even if more bytes follow", async () => {
  const wire = sse({ type: "start" }) + "data: [DONE]\n\n" + sse({ type: "finish" });
  const events = await collect(streamEvents({ url: URL_UNDER_TEST, token: "t", text: "Hi", fetchImpl: respondWith(bodyOf(text(wire))) }));
  assert.deepEqual(events.map((e) => e.type), ["start"]);
});

// ---- failures ----
test("a refused request becomes an error with the status and the server's explanation", async () => {
  const refuse = (status: number, body: string) => (async () => new Response(body, { status })) as typeof fetch;
  await assert.rejects(collect(streamEvents({ url: URL_UNDER_TEST, token: "t", text: "x", fetchImpl: refuse(401, '{"detail":"Invalid or expired token"}') })), (error: unknown) => {
    assert.ok(error instanceof StreamHttpError);
    assert.equal(error.status, 401);
    return true;
  });
  await assert.rejects(collect(streamEvents({ url: URL_UNDER_TEST, token: "t", text: "x", fetchImpl: refuse(422, '{"detail":"Please type a message."}') })), (error: unknown) => {
    assert.ok(error instanceof StreamHttpError);
    assert.equal(error.detail, "Please type a message.");
    return true;
  });
  await assert.rejects(collect(streamEvents({ url: URL_UNDER_TEST, token: "t", text: "x", fetchImpl: refuse(502, "<html>bad gateway</html>") })), (error: unknown) => {
    assert.ok(error instanceof StreamHttpError);
    assert.equal(error.detail, "");
    return true;
  });
});

test("the friendly messages tell a person what to do", () => {
  assert.match(friendlyHttpError(401, ""), /sign in again/i);
  assert.equal(friendlyHttpError(422, "Please type a message."), "Please type a message.");
  assert.match(friendlyHttpError(503, ""), /try again/i);
  assert.match(friendlyHttpError(500, "internal secret detail"), /Something went wrong/);
  assert.doesNotMatch(friendlyHttpError(500, "internal secret detail"), /secret/);
});

// ---- stopping ----
test("when the reader stops, the connection is closed so the server can stop too", async () => {
  const state = { cancelled: false };
  const pieces = [encoder.encode(sse({ type: "start" })), encoder.encode(sse({ type: "finish" })), encoder.encode(sse({ type: "finish" }))];
  for await (const event of streamEvents({ url: URL_UNDER_TEST, token: "t", text: "Hi", fetchImpl: respondWith(bodyOf(pieces, state)) })) {
    assert.equal(event.type, "start");
    break; // the user pressed Stop
  }
  assert.equal(state.cancelled, true);
});

test("aborting in the middle of a run ends it with an AbortError", async () => {
  const controller = new AbortController();
  const fetchImpl = (async (_url: string, init: RequestInit) => {
    const body = new ReadableStream<Uint8Array>({
      start(stream) {
        stream.enqueue(encoder.encode(sse({ type: "start" })));
        init.signal?.addEventListener("abort", () => stream.error(new DOMException("Aborted", "AbortError")));
      },
    });
    return new Response(body, { status: 200 });
  }) as unknown as typeof fetch;

  const received: string[] = [];
  await assert.rejects(
    (async () => {
      for await (const event of streamEvents({ url: URL_UNDER_TEST, token: "t", text: "Hi", signal: controller.signal, fetchImpl })) {
        received.push(event.type);
        controller.abort();
      }
    })(),
    (error: unknown) => (error as Error).name === "AbortError"
  );
  assert.deepEqual(received, ["start"]);
});