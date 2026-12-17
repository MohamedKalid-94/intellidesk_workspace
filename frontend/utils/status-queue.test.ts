import assert from "node:assert/strict";
import { test } from "node:test";
import { StatusQueue } from "./status-queue";

/** A pretend clock and timer, so tests never really wait. */
function fakeTime() {
  let now = 1000;
  let nextId = 1;
  const timers = new Map<number, { at: number; fn: () => void }>();
  return {
    now: () => now,
    setTimer: (fn: () => void, ms: number) => {
      const id = nextId++;
      timers.set(id, { at: now + ms, fn });
      return id as unknown as ReturnType<typeof setTimeout>;
    },
    clearTimer: (id: ReturnType<typeof setTimeout>) => void timers.delete(id as unknown as number),
    advance(ms: number) {
      now += ms;
      for (const [id, timer] of [...timers]) {
        if (timer.at <= now) {
          timers.delete(id);
          timer.fn();
        }
      }
    },
    waiting: () => timers.size,
  };
}

function setup(minMs = 400) {
  const time = fakeTime();
  const shown: (string | null)[] = [];
  const queue = new StatusQueue<string>((value) => shown.push(value), minMs, time.now, time.setTimer, time.clearTimer);
  return { time, shown, queue };
}

test("the first message appears at once", () => {
  const { shown, queue } = setup();
  queue.push("Planning…");
  assert.deepEqual(shown, ["Planning…"]);
});

test("a second message waits until the first has been visible long enough", () => {
  const { time, shown, queue } = setup();
  queue.push("Planning…");
  time.advance(100);
  queue.push("Working…");
  assert.deepEqual(shown, ["Planning…"]);
  time.advance(299);
  assert.deepEqual(shown, ["Planning…"]);
  time.advance(1);
  assert.deepEqual(shown, ["Planning…", "Working…"]);
});

test("when several arrive during the wait, only the newest is shown", () => {
  const { time, shown, queue } = setup();
  queue.push("one");
  time.advance(50);
  queue.push("two");
  queue.push("three");
  queue.push("four");
  time.advance(400);
  assert.deepEqual(shown, ["one", "four"]);
});

test("a message that arrives after the minimum time appears at once", () => {
  const { time, shown, queue } = setup();
  queue.push("one");
  time.advance(500);
  queue.push("two");
  assert.deepEqual(shown, ["one", "two"]);
  assert.equal(time.waiting(), 0);
});

test("clearing is immediate and cancels anything waiting", () => {
  const { time, shown, queue } = setup();
  queue.push("one");
  time.advance(10);
  queue.push("two");
  queue.clear();
  assert.deepEqual(shown, ["one", null]);
  assert.equal(time.waiting(), 0);
  time.advance(1000);
  assert.deepEqual(shown, ["one", null]);
});

test("pushing null clears, and clearing when nothing is shown does nothing", () => {
  const { shown, queue } = setup();
  queue.clear();
  assert.deepEqual(shown, []);
  queue.push("one");
  queue.push(null);
  assert.deepEqual(shown, ["one", null]);
});

test("after a clear, the next message appears at once", () => {
  const { shown, queue } = setup();
  queue.push("one");
  queue.clear();
  queue.push("two");
  assert.deepEqual(shown, ["one", null, "two"]);
});