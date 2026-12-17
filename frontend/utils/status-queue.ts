/**
 * Keeps a temporary status line on screen long enough to read.
 *
 * Without it, a quick run flashes "Planning…", "Working…", "Checking…" for a few milliseconds each and looks broken.
 * A new message waits until the current one has been visible for `minMs`. If several arrive while waiting,
 * only the newest is shown. Clearing is immediate.
 */
export class StatusQueue<T> {
  private current: T | null = null;
  private shownAt = 0;
  private pending: { value: T } | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor(
    private onChange: (value: T | null) => void,
    private minMs = 400,
    private now: () => number = () => Date.now(),
    private setTimer: (fn: () => void, ms: number) => ReturnType<typeof setTimeout> = (fn, ms) => setTimeout(fn, ms),
    private clearTimer: (id: ReturnType<typeof setTimeout>) => void = (id) => clearTimeout(id)
  ) {}

  push(value: T | null): void {
    if (value === null) {
      this.clear();
      return;
    }
    if (this.current === null) {
      this.show(value);
      return;
    }
    const wait = this.minMs - (this.now() - this.shownAt);
    if (wait <= 0) {
      this.show(value);
      return;
    }
    this.pending = { value }; // only the newest waiting message matters
    if (this.timer === null) {
      this.timer = this.setTimer(() => {
        this.timer = null;
        const next = this.pending;
        this.pending = null;
        if (next) this.show(next.value);
      }, wait);
    }
  }

  clear(): void {
    if (this.timer !== null) {
      this.clearTimer(this.timer);
      this.timer = null;
    }
    this.pending = null;
    if (this.current !== null) {
      this.current = null;
      this.onChange(null);
    }
  }

  private show(value: T): void {
    this.current = value;
    this.shownAt = this.now();
    this.onChange(value);
  }
}