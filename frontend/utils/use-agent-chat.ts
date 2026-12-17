"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { applyEvent, emptyRun, type AgentStatus } from "@/utils/chat-state";
import { StatusQueue } from "@/utils/status-queue";
import { friendlyHttpError, StreamHttpError, streamEvents } from "@/utils/stream";
import { createClient } from "@/utils/supabase/client";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type ChatMessage = {
  id: number;
  role: "user" | "assistant";
  text: string;
  error?: string; // shown under the text, which may be partly written
  stopped?: boolean; // the user pressed Stop
};

export function useAgentChat(projectId?: string) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [status, setStatus] = useState<AgentStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const controllerRef = useRef<AbortController | null>(null);
  const counterRef = useRef(0);

  // Leaving the page closes the connection, and that is what stops the work on the server.
  useEffect(() => {
    return () => controllerRef.current?.abort();
  }, []);

  const stop = useCallback(() => controllerRef.current?.abort(), []);

  const send = useCallback(
    async (input: string) => {
      const text = input.trim();
      if (!text || busy) return;

      const userId = ++counterRef.current;
      const replyId = ++counterRef.current;
      const update = (change: Partial<ChatMessage>) =>
        setMessages((all) => all.map((message) => (message.id === replyId ? { ...message, ...change } : message)));
      setMessages((all) => [...all, { id: userId, role: "user", text }, { id: replyId, role: "assistant", text: "" }]);
      setBusy(true);

      const controller = new AbortController();
      controllerRef.current = controller;
      const queue = new StatusQueue<AgentStatus>(setStatus); // keeps each status line readable for a moment
      let run = emptyRun();

      try {
        const {
          data: { session },
        } = await createClient().auth.getSession();
        if (!session) {
          update({ error: "Your session has ended. Please sign in again." });
          return;
        }

        for await (const event of streamEvents({
          url: `${API_BASE_URL}/api/chat/stream`,
          token: session.access_token,
          text,
          projectId,
          signal: controller.signal,
        })) {
          run = applyEvent(run, event);
          queue.push(run.status);
          update({ text: run.text, error: run.error ?? undefined });
        }

        if (!run.finished && !run.error && !controller.signal.aborted) {
          update({ error: "The connection ended early, so this answer may be incomplete." });
        }
      } catch (error) {
        if ((error as Error).name === "AbortError") update({ stopped: true });
        else if (error instanceof StreamHttpError) update({ error: friendlyHttpError(error.status, error.detail) });
        else update({ error: "Could not reach the backend. Is it running?" });
      } finally {
        queue.clear();
        controllerRef.current = null;
        setBusy(false);
      }
    },
    [busy, projectId]
  );

  return { messages, status, busy, send, stop };
}