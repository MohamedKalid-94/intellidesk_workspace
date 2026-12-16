import Link from "next/link";
import { notFound } from "next/navigation";
import ChatBox from "@/components/chat-box";
import UploadPanel from "@/components/upload-panel";
import { createClient } from "@/utils/supabase/server";

export default async function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const supabase = await createClient();

  // Row level security means a project that is not yours comes back empty, so it 404s.
  const { data: project } = await supabase
    .from("projects")
    .select("id, title, description")
    .eq("id", id)
    .maybeSingle();
  if (!project) notFound();

  // One row per uploaded file, with its chunk count (the document_files view obeys row level security).
  const { data: files, error } = await supabase
    .from("document_files")
    .select("file_name, chunks, uploaded_at")
    .eq("project_id", project.id)
    .order("uploaded_at", { ascending: false });

  return (
    <main style={{ padding: 32, maxWidth: 720, margin: "0 auto" }}>
      <p><Link href="/dashboard">&larr; All projects</Link></p>
      <h1 style={{ marginBottom: 4 }}>{project.title}</h1>
      {project.description && <p style={{ marginTop: 0 }}>{project.description}</p>}

      <h2>Documents</h2>
      <UploadPanel projectId={project.id} />
      {error && <p role="alert">Could not load the document list. Please refresh the page.</p>}
      {!error && files?.length === 0 && <p>No documents yet. Upload a PDF to ask questions about it.</p>}
      {files && files.length > 0 && (
        <ul>
          {files.map((file) => (
            <li key={file.file_name}>
              {file.file_name}{" "}
              <small style={{ opacity: 0.7 }}>
                {file.chunks} chunks · {new Date(file.uploaded_at).toLocaleString()}
              </small>
            </li>
          ))}
        </ul>
      )}

      <h2>Ask a question</h2>
      <ChatBox projectId={project.id} />
    </main>
  );
}