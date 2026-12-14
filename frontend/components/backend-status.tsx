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
  const [state, setState] = useState<State>({ kind: "checking" });
  const [runId, setRunId] = useState(0); // changing this starts a fresh check

  useEffect(() => {
    const controller = new AbortController();

    waitForBackend(`${API_BASE_URL}/health`, {
      signal: controller.signal,
      onWaking: (attempt) => setState({ kind: "waking", attempt }),
    }).then((result) => {
      if (controller.signal.aborted) return; // the page was closed or a newer check started
      setState(result.ok ? { kind: "ok", message: result.message } : { kind: "down", message: result.message });
    });

    return () => controller.abort();
  }, [runId]);

  function retry() {
    setState({ kind: "checking" });
    setRunId((n) => n + 1);
  }

  if (state.kind === "checking") return <p>Checking the connection...</p>;
  if (state.kind === "waking") {
    return (
      <p role="status">
        Waking up the server. This can take up to a minute on the free plan (try {state.attempt + 1})...
      </p>
    );
  }
  if (state.kind === "ok") return <p>Backend reachable: {state.message}</p>;

  return (
    <p role="alert">
      Backend unreachable ({state.message}). <button onClick={retry}>Try again</button>
    </p>
  );
}