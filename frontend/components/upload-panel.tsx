"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/utils/supabase/client";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const MAX_BYTES = 10 * 1024 * 1024;

export default function UploadPanel({ projectId }: { projectId: string }) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  async function upload(file: File) {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setStatus("Please choose a PDF file.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setStatus("That file is larger than 10 MB.");
      return;
    }

    setBusy(true);
    setStatus(`Reading and indexing ${file.name}. Large files can take a minute...`);
    try {
      const { data: { session } } = await createClient().auth.getSession();
      if (!session) {
        setStatus("Please sign in again.");
        return;
      }

      const body = new FormData();
      body.append("file", file); // no Content-Type header: the browser adds it, with the multipart boundary
      body.append("project_id", projectId);

      const res = await fetch(`${API_BASE_URL}/api/documents`, {
        method: "POST",
        headers: { Authorization: `Bearer ${session.access_token}` },
        body,
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        setStatus(typeof data.detail === "string" ? data.detail : "Upload failed. Please try again.");
        return;
      }
      const pages = `${data.pages} page${data.pages === 1 ? "" : "s"}`;
      setStatus(`Done: ${data.file_name} has ${pages}, stored as ${data.chunks} searchable chunks.`);
      router.refresh(); // reload the server-rendered file list
    } catch {
      setStatus("Could not reach the backend. Is it running?");
    } finally {
      setBusy(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  return (
    <div style={{ margin: "16px 0" }}>
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf,.pdf"
        disabled={busy}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) upload(file);
        }}
      />
      {status && <p role="status" style={{ marginTop: 8 }}>{status}</p>}
    </div>
  );
}