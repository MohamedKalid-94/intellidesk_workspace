
"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/utils/supabase/client";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const MAX_BYTES = 10 * 1024 * 1024;

export default function UploadPanel({
  projectId,
}: {
  projectId: string;
}) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);

  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);

  // Prevent the browser from opening files dropped outside
  // the upload component.
  useEffect(() => {
    function preventBrowserFileOpen(event: DragEvent) {
      event.preventDefault();
    }

    window.addEventListener("dragover", preventBrowserFileOpen);
    window.addEventListener("drop", preventBrowserFileOpen);

    return () => {
      window.removeEventListener(
        "dragover",
        preventBrowserFileOpen
      );

      window.removeEventListener(
        "drop",
        preventBrowserFileOpen
      );
    };
  }, []);

  // Validate and upload the selected PDF.
  async function upload(file: File) {
    if (busy) return;

    if (
      file.type !== "application/pdf" &&
      !file.name.toLowerCase().endsWith(".pdf")
    ) {
      setStatus("Invalid file. Please select a PDF.");
      return;
    }

    if (file.size === 0) {
      setStatus("The selected PDF file is empty.");
      return;
    }

    if (file.size > MAX_BYTES) {
      setStatus("File size exceeds the 10 MB limit.");
      return;
    }

    setBusy(true);
    setStatus(`Uploading ${file.name}...`);

    try {
      // Get the authenticated Supabase session.
      const supabase = createClient();

      const {
        data: { session },
        error: sessionError,
      } = await supabase.auth.getSession();

      if (sessionError || !session) {
        setStatus("Session expired. Please sign in again.");
        return;
      }

      // Prepare multipart form data.
      const body = new FormData();

      body.append("file", file);
      body.append("project_id", projectId);

      setStatus(
        `Uploading and indexing ${file.name}. Please wait...`
      );

      // Send the PDF to the existing backend endpoint.
      const response = await fetch(
        `${API_BASE_URL}/api/documents`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${session.access_token}`,
          },
          body,
        }
      );

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        setStatus(
          typeof data.detail === "string"
            ? data.detail
            : `Upload failed. Server returned ${response.status}.`
        );

        return;
      }

      // Show successful upload information.
      const fileName = data.file_name ?? file.name;
      const chunks = data.chunks ?? 0;
      const pages = data.pages;

      setStatus(
        `Successfully uploaded ${fileName}. ` +
        (pages !== undefined ? `${pages} pages · ` : "") +
        `${chunks} searchable chunks created.`
      );

      // Refresh the server-rendered document list.
      router.refresh();
    } catch (error) {
      console.error("PDF upload error:", error);

      setStatus(
        "Could not reach the backend. Check your API URL and backend server."
      );
    } finally {
      setBusy(false);

      if (inputRef.current) {
        inputRef.current.value = "";
      }
    }
  }

  // Handle drag enter.
  function handleDragEnter(
    event: React.DragEvent<HTMLDivElement>
  ) {
    event.preventDefault();
    event.stopPropagation();

    if (!busy) {
      setDragging(true);
    }
  }

  // Handle drag over.
  function handleDragOver(
    event: React.DragEvent<HTMLDivElement>
  ) {
    event.preventDefault();
    event.stopPropagation();

    event.dataTransfer.dropEffect = "copy";

    if (!busy) {
      setDragging(true);
    }
  }

  // Handle drag leave.
  function handleDragLeave(
    event: React.DragEvent<HTMLDivElement>
  ) {
    event.preventDefault();
    event.stopPropagation();

    if (
      !event.currentTarget.contains(
        event.relatedTarget as Node | null
      )
    ) {
      setDragging(false);
    }
  }

  // Handle dropped files.
  function handleDrop(
    event: React.DragEvent<HTMLDivElement>
  ) {
    event.preventDefault();
    event.stopPropagation();

    setDragging(false);

    if (busy) return;

    const files = event.dataTransfer.files;

    if (!files || files.length === 0) {
      setStatus("No file detected. Please try again.");
      return;
    }

    if (files.length > 1) {
      setStatus("Please upload one PDF file at a time.");
      return;
    }

    void upload(files[0]);
  }

  // Handle file selection using the browse button.
  function handleFileSelection(
    event: React.ChangeEvent<HTMLInputElement>
  ) {
    const file = event.target.files?.[0];

    if (file) {
      void upload(file);
    }
  }

  return (
    <div
      className={`id-dropzone ${
        dragging ? "id-drag-active" : ""
      }`}
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      aria-label="PDF upload drop area"
    >
      <div className="id-upload-icon" aria-hidden="true">
        {busy ? "⏳" : "☁"}
      </div>

      <h3>
        {busy
          ? "Processing your document..."
          : dragging
            ? "Drop your PDF here"
            : "Upload your PDF"}
      </h3>

      <p className="id-panel-sub">
        {busy
          ? "Please wait while IntelliDesk processes your document."
          : "Drag and drop your PDF here or browse your files."}
      </p>

      <button
        type="button"
        className="id-btn id-btn-primary"
        disabled={busy}
        onClick={() => inputRef.current?.click()}
      >
        {busy ? "Uploading..." : "Browse PDF"}
      </button>

      <input
        ref={inputRef}
        type="file"
        accept=".pdf,application/pdf"
        hidden
        disabled={busy}
        onChange={handleFileSelection}
      />

      <p className="id-card-meta">
        PDF files only · Maximum file size: 10 MB
      </p>

      {busy && (
        <div
          className="id-upload-progress"
          role="status"
          aria-live="polite"
        >
          <span className="id-upload-spinner" />
          Uploading and indexing your document...
        </div>
      )}

      {status && !busy && (
        <p
          className={`id-status ${
            status.startsWith("Successfully")
              ? "id-status-success"
              : "id-status-error"
          }`}
          role="status"
          aria-live="polite"
        >
          {status}
        </p>
      )}
    </div>
  );
}
