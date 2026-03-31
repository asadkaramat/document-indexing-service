import { useState } from "react";
import { devLogin } from "../api/auth";
import { useAuth } from "../context/AuthContext";

export default function Login() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!email.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const data = await devLogin(email.trim());
      login(data.access_token, data.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={styles.container}>
      <div style={styles.card}>
        <h1 style={styles.title}>Doc Indexing Service</h1>
        <p style={styles.subtitle}>Enter any email to sign in or create an account</p>
        <form onSubmit={handleSubmit} style={styles.form}>
          <input
            style={styles.input}
            type="email"
            placeholder="you@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoFocus
            required
          />
          <button style={styles.button} type="submit" disabled={loading}>
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>
        {error && <p style={styles.error}>{error}</p>}
        <p style={styles.hint}>No password needed — first login auto-creates your account</p>
      </div>
    </div>
  );
}

const styles = {
  container: {
    minHeight: "100vh",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    background: "#f0f2f5",
    fontFamily: "sans-serif",
  },
  card: {
    background: "#fff",
    borderRadius: 12,
    padding: "48px 40px",
    boxShadow: "0 4px 24px rgba(0,0,0,0.1)",
    textAlign: "center",
    maxWidth: 400,
    width: "100%",
  },
  title: { margin: "0 0 8px", fontSize: 24, color: "#1a1a1a" },
  subtitle: { margin: "0 0 28px", color: "#666", fontSize: 14 },
  form: { display: "flex", flexDirection: "column", gap: 12 },
  input: {
    padding: "11px 14px",
    border: "1px solid #ddd",
    borderRadius: 6,
    fontSize: 14,
    outline: "none",
  },
  button: {
    padding: "11px",
    background: "#1a73e8",
    color: "#fff",
    border: "none",
    borderRadius: 6,
    fontSize: 15,
    fontWeight: 600,
    cursor: "pointer",
  },
  error: { color: "#c00", fontSize: 13, marginTop: 8 },
  hint: { margin: "20px 0 0", fontSize: 12, color: "#aaa" },
};
