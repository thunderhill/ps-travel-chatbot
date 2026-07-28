const BASE_URL = "http://localhost:8000";

async function request(path, options) {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `${res.status} ${res.statusText}`);
  }
  return res.json();
}

export const listDemoUsers = () => request("/auth/demo-users");

export const login = (customerId) =>
  request("/auth/login", {
    method: "POST",
    body: JSON.stringify({ customer_id: customerId }),
  });

export const sendMessage = (sessionId, message) =>
  request("/chat", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId, message }),
  });
