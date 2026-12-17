import type { AgentStatus as Status } from "@/utils/chat-state";

/**
 * The temporary "what is happening now" line. It never goes through the answer text or any markdown,
 * so it cannot end up in the saved conversation. The outer box is always there, so screen readers hear
 * each change and the page does not jump when the badge appears.
 */
export default function AgentStatus({ status }: { status: Status | null }) {
  return (
    <div role="status" aria-live="polite" style={{ minHeight: 32 }}>
      {status?.label && (
        <span
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 8,
            padding: "4px 12px",
            borderRadius: 999,
            fontSize: 14,
            background: "rgba(127, 127, 127, 0.15)",
          }}
        >
          <span className="agent-status-dot" aria-hidden="true" />
          {status.label}
        </span>
      )}
    </div>
  );
}