// What the backend streams, and how a run's state is built up from it. No React in this file, so it is easy to test.

export type AgentStatus = {
  action: string; // "node", "plan", "tool_call", "retry", "giveup" or "done"
  label?: string; // the words to show, such as "Searching the web…"
  name?: string; // the tool, for tool_call
  steps?: string[]; // the plan, for plan
  step?: number; // which step, for "Working on step 2 of 3"
  total?: number;
};

export type StreamEvent =
  | { type: "start"; messageId?: string }
  | { type: "text-start"; id: string }
  | { type: "text-delta"; id: string; delta: string }
  | { type: "text-end"; id: string }
  | { type: "data-status"; data: AgentStatus; transient?: boolean }
  | { type: "error"; errorText: string }
  | { type: "finish" };

export const KNOWN_EVENT_TYPES = ["start", "text-start", "text-delta", "text-end", "data-status", "error", "finish"];

export type RunState = {
  text: string; // the answer so far
  status: AgentStatus | null; // the temporary "what is happening now" line
  error: string | null;
  finished: boolean;
};

export const emptyRun = (): RunState => ({ text: "", status: null, error: null, finished: false });

export function applyEvent(state: RunState, event: StreamEvent): RunState {
  switch (event.type) {
    case "text-delta":
      // The answer has begun, so the temporary status line is no longer needed.
      return { ...state, text: state.text + event.delta, status: null };
    case "data-status":
      return { ...state, status: event.data.action === "done" ? null : event.data };
    case "error":
      return { ...state, error: event.errorText, status: null };
    case "finish":
      return { ...state, finished: true, status: null };
    default:
      return state; // start, text-start and text-end need no change
  }
}