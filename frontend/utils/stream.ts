import { KNOWN_EVENT_TYPES, type StreamEvent } from "./chat-state";

/** Cuts a stream of text into Server-Sent Events. Messages end at a blank line, and each starts with "data:". */
export class SseParser {
  private buffer = "";

  /** Give it the next piece of text. It returns the payload of every message that is now complete. */
  push(chunk: string): string[] {
    this.buffer = (this.buffer + chunk).replace(/\r\n/g, "\n");
    const blocks = this.buffer.split("\n\n");
    this.buffer = blocks.pop() ?? ""; // the last piece may be half a message: keep it for the next chunk

    const payloads: string[] = [];
    for (const block of blocks) {
      const data = block
        .split("\n")
        .filter((line) => line.startsWith("data:")) // lines starting with ":" are comments (keep-alives): ignored
        .map((line) => line.slice(5).replace(/^ /, ""));
      if (data.length > 0) payloads.push(data.join("\n"));
    }
    return payloads;
  }
}

/** Turns one payload into an event, or null for anything we do not understand (so one odd message cannot break the chat). */
export function parseEvent(payload: string): StreamEvent | null {
  try {
    const value = JSON.parse(payload);
    if (value && typeof value.type === "string" && KNOWN_EVENT_TYPES.includes(value.type)) {
      return value as StreamEvent;
    }
  } catch {
    // not JSON
  }
  return null;
}

export class StreamHttpError extends Error {
  constructor(
    public status: number,
    public detail: string
  ) {
    super(detail);
    this.name = "StreamHttpError";
  }
}

/** A message a person can act on, for a request the server refused. */
export function friendlyHttpError(status: number, detail: string): string {
  if (status === 401) return "Your session has ended. Please sign in again.";
  if (status === 422 && detail) return detail;
  if (status === 503) return "The AI service is busy right now. Please try again in a moment.";
  return "Something went wrong. Please try again.";
}

export type StreamOptions = {
  url: string; // the full address of the streaming route
  token: string;
  text: string;
  projectId?: string;
  signal?: AbortSignal;
  fetchImpl?: typeof fetch; // so tests can supply a pretend server
};

/** Sends a message and yields each event as it arrives. Stops, and closes the connection, if the reader stops. */
export async function* streamEvents(options: StreamOptions): AsyncGenerator<StreamEvent> {
  const body: Record<string, unknown> = {
    messages: [{ role: "user", parts: [{ type: "text", text: options.text }] }],
  };
  if (options.projectId) body.projectId = options.projectId;

  const response = await (options.fetchImpl ?? fetch)(options.url, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${options.token}` },
    body: JSON.stringify(body),
    signal: options.signal,
  });

  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new StreamHttpError(response.status, typeof data.detail === "string" ? data.detail : "");
  }
  if (!response.body) throw new Error("The server sent no stream.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder(); // remembers half a character between pieces, so non-English text is never split
  const parser = new SseParser();
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) return;
      for (const payload of parser.push(decoder.decode(value, { stream: true }))) {
        if (payload === "[DONE]") return;
        const event = parseEvent(payload);
        if (event) yield event;
      }
    }
  } finally {
    await reader.cancel().catch(() => {}); // closing the connection is what tells the server to stop
  }
}