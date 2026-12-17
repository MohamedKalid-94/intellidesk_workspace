
"use client";

import { useState } from "react";
import AgentStatus from "@/components/agent-status";
import { useAgentChat } from "@/utils/use-agent-chat";

const suggestedPrompts = [
  {
    icon: "✦",
    label: "Summarize my documents",
    prompt: "Summarize my uploaded documents and highlight the most important points.",
  },
  {
    icon: "⇄",
    label: "Compare two PDFs",
    prompt: "Compare my uploaded PDF documents and explain their key similarities and differences.",
  },
  {
    icon: "⌕",
    label: "Find key insights",
    prompt: "Analyze my documents and identify the most important insights, facts, and takeaways.",
  },
];

export default function ChatBox({
  projectId,
  showSuggestions = false,
}: {
  projectId?: string;
  showSuggestions?: boolean;
}) {
  const { messages, status, busy, send, stop } =
    useAgentChat(projectId);

  const [input, setInput] = useState("");

  function submit() {
    const message = input.trim();

    if (!message || busy) return;

    void send(message);
    setInput("");
  }

  function selectPrompt(prompt: string) {
    if (busy) return;
    setInput(prompt);
  }

  return (
    <section className="id-chat">
      <div
        className="id-chat-messages"
        aria-live="polite"
        aria-busy={busy}
      >
        {messages.length === 0 ? (
          <div className="id-empty">
            <div className="id-empty-icon" aria-hidden="true">
              ✦
            </div>

            <h3>Start a conversation</h3>

            <p>
              Ask a question about your documents or start
              with a general question.
            </p>
          </div>
        ) : (
          messages.map((message) => {
            const isUser = message.role === "user";

            return (
              <div
                key={message.id}
                className={`id-message ${
                  isUser
                    ? "id-message-user"
                    : "id-message-assistant"
                }`}
              >
                <span className="id-message-role">
                  {isUser ? "You" : "IntelliDesk"}
                </span>

                {message.text && (
                  <div className="id-message-text">
                    {message.text}
                  </div>
                )}

                {message.stopped && (
                  <p className="id-card-meta">
                    Response stopped.
                  </p>
                )}

                {message.error && (
                  <p
                    className="id-status id-status-error"
                    role="alert"
                  >
                    {message.error}
                  </p>
                )}

                {!isUser &&
                  busy &&
                  !message.text &&
                  !message.error && (
                    <p className="id-panel-sub">
                      IntelliDesk is thinking...
                    </p>
                  )}
              </div>
            );
          })
        )}
      </div>

      <div className="id-agent-status">
        <AgentStatus status={status} />
      </div>

      <form
        className="id-chat-compose"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <input
          className="id-input id-chat-input"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={(event) => {
            if (
              event.key === "Enter" &&
              !event.nativeEvent.isComposing
            ) {
              event.preventDefault();
              submit();
            }
          }}
          placeholder="Ask IntelliDesk something..."
          aria-label="Your message"
          disabled={busy}
        />

        {busy ? (
          <button
            type="button"
            className="id-btn id-chat-send id-chat-stop"
            onClick={stop}
          >
            Stop
          </button>
        ) : (
          <button
            type="submit"
            className="id-btn id-btn-primary id-chat-send"
            disabled={!input.trim()}
          >
            Send <span aria-hidden="true">→</span>
          </button>
        )}
      </form>

      <p className="id-chat-hint">
        Press Enter to send · Your AI workspace assistant
      </p>

      {showSuggestions && messages.length === 0 && (
        <div className="id-suggestions">
          <span className="id-suggestions-label">
            Try asking
          </span>

          <div className="id-suggestions-list">
            {suggestedPrompts.map((item) => (
              <button
                key={item.label}
                type="button"
                className="id-chip"
                onClick={() => selectPrompt(item.prompt)}
                disabled={busy}
                aria-label={`Use prompt: ${item.label}`}
              >
                <span aria-hidden="true">{item.icon}</span>
                {item.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
