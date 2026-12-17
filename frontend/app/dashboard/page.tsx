import Link from "next/link";
import SignOutButton from "@/components/sign-out-button";
import { createClient } from "@/utils/supabase/server";
import { createProject, deleteProject } from "./actions";

export default async function DashboardPage() {
  const supabase = await createClient();

  const {
    data: { user },
  } = await supabase.auth.getUser();

  const { data: projects, error } = await supabase
    .from("projects")
    .select("id, title, description, created_at")
    .order("created_at", { ascending: false });

  return (
    <main className="id-page">
      <div className="id-page-title-row">
        <div>
          <Link href="/" className="id-back-link">
            ← IntelliDesk
          </Link>
          <h1>Your projects</h1>
          <p className="id-panel-sub">
            Manage your document workspaces and AI conversations.
          </p>
          <p className="id-card-meta">
            Signed in as {user?.email ?? "Unknown user"}
          </p>
        </div>

        <SignOutButton />
      </div>

      <section className="id-panel">
        <h2>Create a workspace</h2>
        <p className="id-panel-sub">
          Create a project to organize your documents and conversations.
        </p>

        <form action={createProject} className="id-form-row">
          <input
            className="id-input"
            name="title"
            placeholder="Project name"
            aria-label="Project name"
            required
            maxLength={100}
          />

          <input
            className="id-input"
            name="description"
            placeholder="Description (optional)"
            aria-label="Project description"
          />

          <button className="id-btn id-btn-primary" type="submit">
            + Create project
          </button>
        </form>
      </section>

      <section style={{ marginTop: 32 }}>
        <div className="id-page-title-row">
          <div>
            <h2>Your workspaces</h2>
            <p className="id-panel-sub">
              {projects?.length ?? 0} project(s)
            </p>
          </div>
        </div>

        {error && (
          <p className="id-status id-status-error" role="alert">
            Could not load your projects. Please refresh the page.
          </p>
        )}

        {!error && projects?.length === 0 && (
          <div className="id-panel id-empty">
            <h3>No projects yet</h3>
            <p>Create your first project to get started with IntelliDesk.</p>
          </div>
        )}

        <div className="id-project-grid">
          {projects?.map((project) => (
            <article className="id-project-card" key={project.id}>
              <div className="id-file-icon" aria-hidden="true">
                📁
              </div>

              <h3 style={{ marginTop: 16 }}>{project.title}</h3>

              <p className="id-panel-sub">
                {project.description || "No description added."}
              </p>

              <p className="id-card-meta">
                Created{" "}
                {new Date(project.created_at).toLocaleDateString()}
              </p>

              <div className="id-form-row" style={{ marginTop: 18 }}>
                <Link
                  href={`/project/${project.id}`}
                  className="id-btn id-btn-primary"
                >
                  Open workspace →
                </Link>

                <form action={deleteProject}>
                  <input
                    type="hidden"
                    name="id"
                    value={project.id}
                  />
                  <button
                    type="submit"
                    className="id-btn id-btn-danger"
                  >
                    Delete
                  </button>
                </form>
              </div>
            </article>
          ))}
        </div>
      </section>

      <div style={{ marginTop: 32 }}>
        <SignOutButton />
      </div>
    </main>
  );
}