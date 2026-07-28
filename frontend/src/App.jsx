import { useState } from "react";
import Login from "./Login";
import Chat from "./Chat";
import "./App.css";

function App() {
  const [session, setSession] = useState(null);

  if (!session) {
    return <Login onLogin={setSession} />;
  }
  return <Chat session={session} onLogout={() => setSession(null)} />;
}

export default App;
