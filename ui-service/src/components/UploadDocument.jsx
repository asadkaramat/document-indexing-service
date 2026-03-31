import { useState, useRef } from "react";
import { uploadDocument } from "../api/documents";
import { useAuth } from "../context/AuthContext";

export default function UploadDocument({ onUploaded }) {
  const { token } = useAuth();
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(false);
  const fileRef = useRef();

  async function handleUpload() {
    const file = fileRef.current?.files?.[0];
    if (!file) return setStatus({ type: "error", msg: "No file selected" });
    const allowed = [".txt", ".pdf", ".docx"];
    if (!allowed.some(ext => file.name.toLowerCase().endsWith(ext))) {
      return setStatus({ type: "error", msg: "Only .txt, .pdf, and .docx files are supported" });
    }

    setLoading(true);
    setStatus(null);
    try {
      await uploadDocument(file, token);
      setStatus({ type: "success", msg: `"${file.name}" uploaded successfully` });
      fileRef.current.value = "";
      onUploaded?.();
    } catch (err) {
      setStatus({ type: "error", msg: err.message });
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={styles.container}>
      <h3 style={styles.heading}>Upload Document</h3>
      <div style={styles.row}>
        <input ref={fileRef} type="file" accept=".txt,.pdf,.docx" style={styles.input} />
        <button style={styles.button} onClick={handleUpload} disabled={loading}>
          {loading ? "Uploading..." : "Upload"}
        </button>
      </div>
      {status && (
        <div style={{ ...styles.msg, color: status.type === "error" ? "#c00" : "#0a7" }}>
          {status.msg}
        </div>
      )}
      <p style={styles.hint}>Max 10MB · .txt, .pdf, .docx</p>
    </div>
  );
}

const styles = {
  container: { marginBottom: 24 },
  heading: { margin: "0 0 12px", fontSize: 15, fontWeight: 600 },
  row: { display: "flex", gap: 8, alignItems: "center" },
  input: { flex: 1, fontSize: 13 },
  button: {
    padding: "8px 16px",
    background: "#1a73e8",
    color: "#fff",
    border: "none",
    borderRadius: 6,
    cursor: "pointer",
    fontWeight: 500,
    whiteSpace: "nowrap",
  },
  msg: { marginTop: 8, fontSize: 13 },
  hint: { margin: "6px 0 0", fontSize: 12, color: "#999" },
};
