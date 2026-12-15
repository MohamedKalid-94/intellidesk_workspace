
"use client";

import { useState } from "react";
import { createClient } from "@/utils/supabase/client";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const REQUEST_TIMEOUT = 60000;

export default function ChatBox() {
  const [message, setMessage] = useState("");
  const [reply, setReply] = useState("");
  const [loading, setLoading] = useState(false);

  async function sendMessage() {
    if (!message.trim() || loading) return;

    setLoading(true);
    setReply("");

    const controller = new AbortController();

    const timeoutId = setTimeout(() => {
      controller.abort();
    }, REQUEST_TIMEOUT);

    try {
      // 1. Get Supabase session
      const supabase = createClient();

      const {
        data: sessionData,
        error: sessionError,
      } = await supabase.auth.getSession();

      if (sessionError) {
        throw new Error("Could not retrieve your login session.");
      }

      const session = sessionData.session;

      if (!session) {
        setReply("Your session has expired. Please sign in again.");
        return;
      }

      // 2. Send request to FastAPI backend
      const res = await fetch(`${API_BASE_URL}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${session.access_token}`,
        },
        body: JSON.stringify({
          message: message.trim(),
        }),
        signal: controller.signal,
      });

      // 3. Read backend response
      const data = await res.json().catch(() => ({}));

      // 4. Handle HTTP errors
      if (!res.ok) {
        setReply(
          typeof data.detail === "string"
            ? data.detail
            : `Backend error: HTTP ${res.status}`
        );
        return;
      }

      // 5. Display AI response
      if (typeof data.reply === "string") {
        setReply(data.reply);
      } else {
        setReply("The backend returned an unexpected response.");
      }

    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") {
        setReply(
          "The request timed out after 60 seconds. Please check the backend logs."
        );
      } else {
        setReply(
          error instanceof Error
            ? error.message
            : "Could not reach the backend. Please check whether it is running."
        );
      }
    } finally {
      clearTimeout(timeoutId);
      setLoading(false);
    }
  }

  return (
    <div style={{ marginTop: 24 }}>
      <input
        value={message}
        onChange={(e) => setMessage(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            sendMessage();
          }
        }}
        placeholder="Ask IntelliDesk something..."
        disabled={loading}
        style={{
          padding: 8,
          width: 300,
        }}
      />

      <button
        onClick={sendMessage}
        disabled={loading || !message.trim()}
        style={{
          marginLeft: 8,
          padding: 8,
          cursor: loading ? "not-allowed" : "pointer",
        }}
      >
        {loading ? "Thinking..." : "Send"}
      </button>

      {reply && (
        <p
          style={{
            marginTop: 12,
            whiteSpace: "pre-wrap",
          }}
        >
          {reply}
        </p>
      )}
    </div>
  );
}
