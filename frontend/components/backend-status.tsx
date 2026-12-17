"use client";

import { useEffect, useState } from "react";
import { API_BASE_URL } from "@/utils/api";
import { waitForBackend } from "@/utils/health";

type State =
  | { kind: "checking" }
  | { kind: "waking"; attempt: number }
  | { kind: "ok"; message: string }
  | { kind: "down"; message: string };

export default function BackendStatus() {
  const [state, setState] = useState<State>({
    kind: "checking",
  });

  const [runId, setRunId] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    waitForBackend(`${API_BASE_URL}/health`, {
      signal: controller.signal,
      onWaking: (attempt) => {
        setState({ kind: "waking", attempt });
      },
    }).then((result) => {
      if (controller.signal.aborted) {
        return;
      }

      setState(
        result.ok
          ? { kind: "ok", message: result.message }
          : { kind: "down", message: result.message }
      );
    });

    return () => controller.abort();
  }, [runId]);

  function retry() {
    setState({ kind: "checking" });
    setRunId((current) => current + 1);
  }

  if (state.kind === "checking") {
    return (
      <div className="id-status" role="status">
        <span className="agent-status-dot" />
        {" "}Checking backend connection...
      </div>
    );
  }

  if (state.kind === "waking") {
    return (
      <div className="id-status" role="status">
        <span className="agent-status-dot" />
        {" "}Waking up the server. This can take up to a minute
        (attempt {state.attempt + 1})...
      </div>
    );
  }

  if (state.kind === "ok") {
    return (
      <div className="id-status id-status-success" role="status">
        <span aria-hidden="true">●</span>
        {" "}Backend connected: {state.message}
      </div>
    );
  }

  return (
    <div className="id-status id-status-error" role="alert">
      Backend unreachable: {state.message}

      <button
        type="button"
        className="id-btn"
        onClick={retry}
        style={{ marginLeft: 10 }}
      >
        Try again
      </button>
    </div>
  );
}