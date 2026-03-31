import { useState } from "react";
import { useAuth } from "../context/AuthContext";
import UploadDocument from "./UploadDocument";
import DocumentList from "./DocumentList";
import SearchBar from "./SearchBar";

export default function Dashboard() {
  const { user, logout } = useAuth();
  const [refreshTrigger, setRefreshTrigger] = useState(0);

  return (
    <div style={styles.page}>
      {/* Top bar */}
      <div style={styles.topbar}>
        <span style={styles.brand}>Doc Indexing Service</span>
        <div style={styles.userInfo}>
          <span style={styles.email}>{user?.email}</span>
          <span style={styles.role}>{user?.role}</span>
          <a
            href="http://localhost:3001/dashboards"
            target="_blank"
            rel="noopener noreferrer"
            style={styles.grafanaLink}
          >
            Grafana
          </a>
          <button style={styles.logoutBtn} onClick={logout}>Sign Out</button>
        </div>
      </div>

      {/* Main layout */}
      <div style={styles.layout}>
        {/* Left panel: upload + list */}
        <div style={styles.leftPanel}>
          <UploadDocument onUploaded={() => setRefreshTrigger((t) => t + 1)} />
          <hr style={styles.divider} />
          <DocumentList refreshTrigger={refreshTrigger} />
        </div>

        {/* Right panel: search */}
        <div style={styles.rightPanel}>
          <SearchBar />
        </div>
      </div>
    </div>
  );
}

const styles = {
  page: { minHeight: "100vh", background: "#f0f2f5", fontFamily: "sans-serif" },
  topbar: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    padding: "14px 24px",
    background: "#fff",
    borderBottom: "1px solid #e8eaed",
  },
  brand: { fontWeight: 700, fontSize: 18, color: "#1a73e8" },
  userInfo: { display: "flex", alignItems: "center", gap: 12 },
  email: { fontSize: 14, color: "#444" },
  role: {
    fontSize: 11,
    fontWeight: 600,
    padding: "2px 8px",
    background: "#e8f0fe",
    color: "#1a73e8",
    borderRadius: 12,
    textTransform: "uppercase",
  },
  grafanaLink: {
    padding: "6px 14px",
    background: "none",
    border: "1px solid #1a73e8",
    borderRadius: 6,
    fontSize: 13,
    color: "#1a73e8",
    textDecoration: "none",
  },
  logoutBtn: {
    padding: "6px 14px",
    background: "none",
    border: "1px solid #ddd",
    borderRadius: 6,
    cursor: "pointer",
    fontSize: 13,
    color: "#555",
  },
  layout: {
    display: "flex",
    gap: 24,
    padding: 24,
    maxWidth: 1200,
    margin: "0 auto",
  },
  leftPanel: {
    width: 360,
    flexShrink: 0,
    background: "#fff",
    borderRadius: 10,
    padding: 20,
    boxShadow: "0 1px 6px rgba(0,0,0,0.08)",
    alignSelf: "flex-start",
  },
  rightPanel: {
    flex: 1,
    background: "#fff",
    borderRadius: 10,
    padding: 20,
    boxShadow: "0 1px 6px rgba(0,0,0,0.08)",
  },
  divider: { border: "none", borderTop: "1px solid #eee", margin: "20px 0" },
};
