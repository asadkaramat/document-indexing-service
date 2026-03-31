import { useState } from "react";
import { searchDocuments } from "../api/search";
import { useAuth } from "../context/AuthContext";

const SOURCE_COLORS = {
  semantic: "#e8f0fe",
  keyword: "#e6f4ea",
  both: "#fef7e0",
};
const SOURCE_TEXT = {
  semantic: "#1a73e8",
  keyword: "#137333",
  both: "#b06000",
};

export default function SearchBar() {
  const { token } = useAuth();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null);
  const [tookMs, setTookMs] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  async function handleSearch(e) {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    setResults(null);
    try {
      const data = await searchDocuments(query, token);
      setResults(data.results);
      setTookMs(data.took_ms);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <h3 style={styles.heading}>Search Documents</h3>
      <form onSubmit={handleSearch} style={styles.form}>
        <input
          style={styles.input}
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Ask anything about your documents..."
        />
        <button style={styles.button} type="submit" disabled={loading}>
          {loading ? "Searching..." : "Search"}
        </button>
      </form>

      {error && <p style={styles.error}>{error}</p>}

      {results !== null && (
        <div>
          <p style={styles.meta}>
            {results.length === 0
              ? "No results found."
              : `${results.length} result${results.length > 1 ? "s" : ""} · ${tookMs}ms`}
          </p>
          {results.map((r, i) => (
            <div key={i} style={styles.card}>
              <div style={styles.cardHeader}>
                <span style={styles.cardTitle}>{r.filename}</span>
                <span
                  style={{
                    ...styles.badge,
                    background: SOURCE_COLORS[r.source],
                    color: SOURCE_TEXT[r.source],
                  }}
                >
                  {r.source}
                </span>
              </div>
              <p style={styles.snippet}>{r.chunk_text}</p>
              <span style={styles.score}>score: {r.score}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

const styles = {
  heading: { margin: "0 0 12px", fontSize: 15, fontWeight: 600 },
  form: { display: "flex", gap: 8, marginBottom: 16 },
  input: {
    flex: 1,
    padding: "10px 12px",
    border: "1px solid #ddd",
    borderRadius: 6,
    fontSize: 14,
    outline: "none",
  },
  button: {
    padding: "10px 20px",
    background: "#1a73e8",
    color: "#fff",
    border: "none",
    borderRadius: 6,
    cursor: "pointer",
    fontWeight: 500,
    whiteSpace: "nowrap",
  },
  error: { color: "#c00", fontSize: 13 },
  meta: { fontSize: 13, color: "#666", marginBottom: 12 },
  card: {
    border: "1px solid #e8eaed",
    borderRadius: 8,
    padding: "14px 16px",
    marginBottom: 10,
    background: "#fff",
  },
  cardHeader: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 8,
  },
  cardTitle: { fontWeight: 600, fontSize: 14, color: "#1a1a1a" },
  badge: {
    fontSize: 11,
    fontWeight: 600,
    padding: "2px 8px",
    borderRadius: 12,
    textTransform: "uppercase",
    letterSpacing: "0.5px",
  },
  snippet: { fontSize: 13, color: "#444", margin: "0 0 8px", lineHeight: 1.6 },
  score: { fontSize: 11, color: "#999" },
};
