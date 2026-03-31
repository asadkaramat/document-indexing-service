import { useState, useEffect } from "react";
import { listDocuments, deleteDocument } from "../api/documents";
import { useAuth } from "../context/AuthContext";

export default function DocumentList({ refreshTrigger }) {
  const { token, user } = useAuth();
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [deleting, setDeleting] = useState(null);

  async function load() {
    setLoading(true);
    try {
      const data = await listDocuments(token);
      setDocs(data);
    } catch {
      setDocs([]);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, [refreshTrigger]);

  async function handleDelete(doc) {
    if (!confirm(`Delete "${doc.filename}"?`)) return;
    setDeleting(doc.document_id);
    try {
      await deleteDocument(doc.document_id, token);
      await load();
    } catch (err) {
      alert("Delete failed: " + err.message);
    } finally {
      setDeleting(null);
    }
  }

  if (loading) return <p style={styles.muted}>Loading documents...</p>;
  if (!docs.length) return <p style={styles.muted}>No documents yet. Upload one above.</p>;

  return (
    <div>
      <h3 style={styles.heading}>Documents ({docs.length})</h3>
      {docs.map((doc) => (
        <div key={doc.document_id} style={styles.row}>
          <div style={styles.info}>
            <span style={styles.filename}>{doc.filename}</span>
            <span style={styles.meta}>
              {(doc.size_bytes / 1024).toFixed(1)} KB ·{" "}
              {new Date(doc.created_at).toLocaleDateString()}
            </span>
          </div>
          {user?.role === "owner" && (
            <button
              style={styles.deleteBtn}
              onClick={() => handleDelete(doc)}
              disabled={deleting === doc.document_id}
            >
              {deleting === doc.document_id ? "..." : "Delete"}
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

const styles = {
  heading: { margin: "0 0 12px", fontSize: 15, fontWeight: 600 },
  row: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    padding: "10px 12px",
    marginBottom: 6,
    background: "#f8f9fa",
    borderRadius: 6,
  },
  info: { display: "flex", flexDirection: "column", gap: 2 },
  filename: { fontSize: 14, fontWeight: 500, color: "#1a1a1a" },
  meta: { fontSize: 12, color: "#888" },
  deleteBtn: {
    padding: "4px 12px",
    background: "#fff",
    color: "#c00",
    border: "1px solid #c00",
    borderRadius: 4,
    cursor: "pointer",
    fontSize: 12,
  },
  muted: { color: "#888", fontSize: 14 },
};
