const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: { "Content-Type": "application/json", ...options.headers },
    });
  } catch {
    throw new Error(`Cannot reach the API at ${API_BASE}. Start the FastAPI server and try again.`);
  }
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof payload.detail === "string" ? payload.detail : `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return payload;
}

export const api = {
  health: () => request("/health"),
  invoices: () => request("/invoices"),
  vendors: () => request("/vendors"),
  processInvoice: (id, useMemory) => request(`/invoices/${encodeURIComponent(id)}/process?use_memory=${useMemory}`, { method: "POST" }),
  feedback: (id, body) => request(`/invoices/${encodeURIComponent(id)}/feedback`, {
    method: "POST",
    body: JSON.stringify(body),
  }),
  vendorMemory: (id) => request(`/vendors/${encodeURIComponent(id)}/memory?limit=5`),
  vendorPolicy: (id) => request(`/vendors/${encodeURIComponent(id)}/policy`),
  learningCurve: () => request("/stats/learning-curve"),
};

export { API_BASE };
