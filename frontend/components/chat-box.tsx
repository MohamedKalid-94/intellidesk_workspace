"use client";

import { useState } from "react";
import AgentStatus from "@/components/agent-status";
import { useAgentChat } from "@/utils/use-agent-chat";

export default function ChatBox({ projectId }: { projectId?: string }) {
  const { messages, status, busy, send, stop } = useAgentChat(projectId);
  const [input, setInput] = useState("");

  function submit() {
    if (!input.trim() || busy) return;
    void send(input);
    setInput("");
  }

  return (
    <div style={{ marginTop: 24 }}>
      <div style={{ display: "grid", gap: 12 }} aria-busy={busy}>
        {messages.map((message) => (
          <div key={message.id} style={{ textAlign: message.role === "user" ? "right" : "left" }}>
            <div style={{ fontSize: 12, opacity: 0.6 }}>{message.role === "user" ? "You" : "IntelliDesk"}</div>
            {message.text && <p style={{ whiteSpace: "pre-wrap", margin: "2px 0" }}>{message.text}</p>}
            {message.stopped && <p style={{ opacity: 0.6, margin: "2px 0" }}>(stopped)</p>}
            {message.error && (
              <p role="alert" style={{ color: "crimson", margin: "2px 0" }}>
                {message.error}
              </p>
            )}
          </div>
        ))}
      </div>

      <AgentStatus status={status} />

      <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.nativeEvent.isComposing) submit(); // Enter while typing in an IME is not "send"
          }}
          placeholder="Ask IntelliDesk something..."
          aria-label="Your message"
          style={{ padding: 8, flex: 1 }}
        />
        {busy ? (
          <button onClick={stop} style={{ padding: 8 }}>
            Stop
          </button>
        ) : (
          <button onClick={submit} disabled={!input.trim()} style={{ padding: 8 }}>
            Send
          </button>
        )}
      </div>
    </div>
  );
}