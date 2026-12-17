
import Link from "next/link";
import BackendStatus from "@/components/backend-status";
import ChatBox from "@/components/chat-box";

export default function Home() {
  return (
    <div className="id-shell">
      <aside className="id-sidebar">
        <div className="id-brand">
          <div className="id-brand-mark">✦</div>
          <div>
            <div className="id-brand-name">
              Intelli<span>Desk</span>
            </div>
            <div className="id-brand-sub">AI KNOWLEDGE WORKSPACE</div>
          </div>
        </div>

        <div className="id-nav-label">Workspace</div>

        <nav className="id-nav" aria-label="Main navigation">
          <Link className="active" href="/">
            <span className="id-nav-icon">⌂</span>
            Home
          </Link>

          <Link href="/dashboard">
            <span className="id-nav-icon">▦</span>
            Projects
          </Link>

          <Link href="/login">
            <span className="id-nav-icon">◫</span>
            Sign in
          </Link>
        </nav>

        <div className="id-sidebar-bottom">
          <div className="id-avatar">ID</div>
          <div>
            <div className="id-user-name">Your AI workspace</div>
            <div className="id-user-email">
              Discover. Understand. Create.
            </div>
          </div>
        </div>
      </aside>

      <main className="id-main">
        <header className="id-topbar">
          <div className="id-breadcrumb">
            ⌂ &nbsp; Home
            <span className="id-breadcrumb-muted"> / Overview</span>
          </div>

          <div className="id-top-actions">
            <div className="id-search-mini">
              <span aria-hidden="true">⌕</span>
              Search projects, documents, or chats...
            </div>

            <Link
              className="id-btn id-btn-primary"
              href="/dashboard"
            >
              Open workspace <span aria-hidden="true">↗</span>
            </Link>
          </div>
        </header>

        <div className="id-content">
          <section className="id-hero">
            <div className="id-orb" aria-hidden="true">✦</div>

            <div className="id-eyebrow">
              Your AI-powered knowledge companion
            </div>

            <h1 className="id-heading">
              Your knowledge,
              <br />
              <span className="id-gradient-text">understood.</span>
            </h1>

            <p className="id-hero-description">
              Ask questions across your documents and the web.
              Get grounded answers, discover connections,
              and move from information to insight.
            </p>

            <div className="id-feature-row">
              <span><b>▤</b> Your documents</span>
              <span><b>◎</b> Live web search</span>
              <span><b>ϟ</b> AI-powered answers</span>
              <span><b>◇</b> Private workspace</span>
            </div>

            <ChatBox showSuggestions />
          </section>

          <div className="id-section-head">
            <h2>Make knowledge work for you</h2>
            <Link className="id-text-link" href="/dashboard">
              Explore projects →
            </Link>
          </div>

          <div className="id-grid">
            <article className="id-card">
              <div className="id-card-icon">▤</div>
              <h3>Ask your documents</h3>
              <p>
                Upload PDFs and ask natural-language questions
                with answers grounded in your files.
              </p>
            </article>

            <article className="id-card">
              <div className="id-card-icon">◎</div>
              <h3>Explore the web</h3>
              <p>
                Bring live web research into the same
                conversation as your private knowledge.
              </p>
            </article>

            <article className="id-card">
              <div className="id-card-icon">ϟ</div>
              <h3>Think with AI</h3>
              <p>
                Stream answers as they happen, follow the
                agent&apos;s progress, and stop whenever you need.
              </p>
            </article>
          </div>

          <div className="id-section-head">
            <h2>System status</h2>
          </div>

          <div className="id-panel id-system-panel">
            <BackendStatus />
          </div>
        </div>
      </main>
    </div>
  );
}
