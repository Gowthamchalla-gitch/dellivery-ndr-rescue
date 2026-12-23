
const BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

async function req(path: string, init?: RequestInit) {
  const response = await fetch(BASE + path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {})
    }
  });

  if (!response.ok) {
    const error = await response.text();
    throw new Error(error || `HTTP ${response.status}`);
  }

  return response.json();
}

export const api = {
  dashboard: () => req("/api/dashboard"),

  shipments: (q = "") =>
    req("/api/shipments" + (q ? "?q=" + encodeURIComponent(q) : "")),

  sync: () =>
    req("/api/sync", { method: "POST" }),

  seedDemo: () =>
    req("/api/demo/seed", { method: "POST" }),

  start: (awb: string) =>
    req(`/api/conversations/${encodeURIComponent(awb)}/start`, {
      method: "POST"
    }),

  conversations: () =>
    req("/api/conversations"),

  conversation: (id: number) =>
    req(`/api/conversations/${id}`),

  send: (id: number, text: string) =>
    req(`/api/conversations/${id}/messages`, {
      method: "POST",
      body: JSON.stringify({ text })
    }),

  takeover: (awb: string) =>
    req(`/api/shipments/${encodeURIComponent(awb)}/takeover`, {
      method: "POST"
    }),

  detail: (awb: string) =>
    req(`/api/shipments/${encodeURIComponent(awb)}`)
};
