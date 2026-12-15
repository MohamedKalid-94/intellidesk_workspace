import Link from "next/link";
import BackendStatus from "@/components/backend-status";
import ChatBox from "@/components/chat-box";

export default function Home() {
  return (
    <main style={{ padding: 32 }}>
      <h1>IntelliDesk</h1>
      <BackendStatus />
      <ChatBox />
      <p style={{ marginTop: 32 }}>
        <Link href="/login">Sign in</Link> · <Link href="/dashboard">Dashboard</Link>
      </p>
    </main>
  );
}