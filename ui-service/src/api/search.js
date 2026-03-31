const BASE = import.meta.env.VITE_SEARCH_SERVICE_URL || "http://localhost:8003";

export async function searchDocuments(query, token, limit = 10) {
  const res = await fetch(`${BASE}/search`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ query, limit }),
  });
  if (!res.ok) throw new Error("Search failed");
  return res.json();
}
