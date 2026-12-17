import type { AgentStatus as Status } from "@/utils/chat-state";

export default function AgentStatus({
  status,
}: {
  status: Status | null;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="id-agent-status"
      style={{ minHeight: 32 }}
    >
      {status?.label && (
        <span className="id-status">
          <span className="agent-status-dot" aria-hidden="true" />
          {" "}{status.label}
        </span>
      )}
    </div>
  );
}