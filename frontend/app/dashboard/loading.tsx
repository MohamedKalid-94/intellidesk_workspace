export default function Loading() {
  return (
    <main aria-busy="true" style={{ padding: 32, maxWidth: 960, margin: "0 auto" }}>
      <h1 style={{ margin: 0 }}>Your projects</h1>
      <p role="status" style={{ opacity: 0.7 }}>
        Loading your projects...
      </p>
      <ul
        style={{
          listStyle: "none",
          padding: 0,
          display: "grid",
          gap: 16,
          gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))",
        }}
      >
        {[0, 1, 2].map((placeholder) => (
          <li
            key={placeholder}
            style={{ border: "1px solid #ddd", borderRadius: 8, height: 96, opacity: 0.5 }}
          />
        ))}
      </ul>
    </main>
  );
}