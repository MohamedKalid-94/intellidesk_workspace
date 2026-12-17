"use client";

import { useState } from "react";
import Link from "next/link";
import { createClient } from "@/utils/supabase/client";

export default function LoginPage() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function signInWithGoogle() {
    setLoading(true);
    setError("");

    try {
      const supabase = createClient();

      const { error: authError } =
        await supabase.auth.signInWithOAuth({
          provider: "google",
          options: {
            redirectTo: `${window.location.origin}/auth/callback`,
          },
        });

      if (authError) {
        setError(authError.message);
        setLoading(false);
      }
    } catch {
      setError("Unable to start Google sign-in. Please try again.");
      setLoading(false);
    }
  }

  return (
    <main className="id-login-wrap">
      <section className="id-login-card">
        <Link href="/" className="id-back-link">
          ← Back to IntelliDesk
        </Link>

        <div className="id-brand-mark" aria-hidden="true">
          ✦
        </div>

        <h1>Welcome to IntelliDesk</h1>

        <p>
          Sign in to manage your projects, upload documents, and
          interact with your AI assistant.
        </p>

        <button
          type="button"
          className="id-btn id-btn-primary"
          onClick={signInWithGoogle}
          disabled={loading}
          style={{ width: "100%", marginTop: 20 }}
        >
          {loading ? "Connecting..." : "Continue with Google"}
        </button>

        {error && (
          <p className="id-status id-status-error" role="alert">
            {error}
          </p>
        )}

        <p className="id-card-meta" style={{ marginTop: 24 }}>
          Secure authentication powered by Supabase.
        </p>
      </section>
    </main>
  );
}