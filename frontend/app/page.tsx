import Link from "next/link";
import BackendStatus from "@/components/backend-status";

export default function Home() {
  return (
    <main style={{ padding: 32 }}>
      <h1>IntelliDesk  v1</h1>
      <BackendStatus />
      <p>
        <Link href="/login">Sign in</Link> · <Link href="/dashboard">Dashboard</Link>
      </p>
    </main>
  );
}
