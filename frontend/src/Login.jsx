import { useEffect, useState } from "react";
import { listDemoUsers, login } from "./api";

export default function Login({ onLogin }) {
  const [users, setUsers] = useState([]);
  const [error, setError] = useState(null);

  useEffect(() => {
    listDemoUsers().then(setUsers).catch((e) => setError(e.message));
  }, []);

  const handleLogin = async (customerId) => {
    setError(null);
    try {
      const session = await login(customerId);
      onLogin(session);
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <div className="login-screen">
      <div className="login-card">
        <h1>IndiWings Support</h1>
        <p className="login-subtitle">
          Demo login &mdash; no real identity provider. Pick a customer profile
          to start the chat session.
        </p>
        {error && <div className="login-error">{error}</div>}
        <div className="user-list">
          {users.map((u) => (
            <button
              key={u.customer_id}
              className="user-card"
              onClick={() => handleLogin(u.customer_id)}
            >
              <div className="user-name">{u.name}</div>
              <div className="user-meta">
                {u.customer_id}
                {u.loyalty_tier ? ` · ${u.loyalty_tier}` : ""}
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
