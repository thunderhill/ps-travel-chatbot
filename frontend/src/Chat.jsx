import { useEffect, useRef, useState } from "react";
import { sendMessage } from "./api";

const AGENT_COLORS = {
  "Input Guardrail": "#7c3aed",
  "Router": "#2563eb",
  "Booking Status": "#0891b2",
  "Disruption": "#d97706",
  "Policy/FAQ": "#059669",
  "Escalation": "#dc2626",
  "Output Guardrail": "#7c3aed",
  "Evaluator": "#0d9488",
};

function AgentBadge({ agent }) {
  const color = AGENT_COLORS[agent] || "#64748b";
  return (
    <span className="agent-badge" style={{ backgroundColor: color }}>
      {agent}
    </span>
  );
}

function TraceEntry({ entry, index }) {
  return (
    <div className="trace-entry" style={{ animationDelay: `${index * 120}ms` }}>
      <div className="trace-entry-header">
        <AgentBadge agent={entry.agent} />
        <span className="trace-tool">{entry.tool}</span>
      </div>
      <pre className="trace-result">{JSON.stringify(entry.result, null, 2)}</pre>
    </div>
  );
}

function VerdictBanner({ label, verdict, reason }) {
  if (!verdict) return null;
  const ok = verdict === "PASS";
  return (
    <div className={`verdict-banner ${ok ? "verdict-pass" : "verdict-flag"}`}>
      <strong>{label}: {verdict}</strong>
      {reason && <div className="verdict-reason">{reason}</div>}
    </div>
  );
}

function fmtCost(n) {
  if (n == null) return "$0.00000";
  return `$${n.toFixed(5)}`;
}

function ObservabilityPanel({ observability, summary }) {
  if (!observability || observability.length === 0) {
    return <div className="empty-state">No LLM calls recorded for this turn.</div>;
  }
  return (
    <>
      <table className="cost-table">
        <thead>
          <tr>
            <th>Agent · step</th>
            <th>Model</th>
            <th>In</th>
            <th>Out</th>
            <th>Latency</th>
            <th>Cost</th>
          </tr>
        </thead>
        <tbody>
          {observability.map((c, i) => (
            <tr key={i}>
              <td>
                <div className="cost-agent">{c.agent}</div>
                <div className="cost-step">{c.step}</div>
              </td>
              <td className="cost-model">{c.model}</td>
              <td>{c.prompt_tokens}</td>
              <td>{c.completion_tokens}</td>
              <td>{c.latency_s}s</td>
              <td>{fmtCost(c.cost_usd)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <td colSpan={2}><strong>Turn total</strong></td>
            <td>{summary.prompt_tokens}</td>
            <td>{summary.completion_tokens}</td>
            <td>{summary.latency_s}s</td>
            <td><strong>{fmtCost(summary.cost_usd)}</strong></td>
          </tr>
        </tfoot>
      </table>
      <p className="cost-note">
        Reference pricing (illustrative, not the TCS gateway's actual — free
        to this project) — shows relative cost across agent steps/models.
      </p>
    </>
  );
}

function ScoreBar({ label, value }) {
  const v = value ?? 0;
  const pct = (v / 5) * 100;
  const color = v >= 4 ? "#16a34a" : v >= 3 ? "#d97706" : "#dc2626";
  return (
    <div className="score-row">
      <span className="score-label">{label}</span>
      <div className="score-track">
        <div className="score-fill" style={{ width: `${pct}%`, backgroundColor: color }} />
      </div>
      <span className="score-value">{value ?? "—"}/5</span>
    </div>
  );
}

function EvaluationCard({ evaluation }) {
  if (!evaluation) {
    return (
      <div className="empty-state">
        No evaluation for this turn — the reply never reached the responder
        (blocked, off-topic, or sensitive-data path).
      </div>
    );
  }
  return (
    <div className="eval-card">
      <ScoreBar label="Groundedness" value={evaluation.groundedness} />
      <ScoreBar label="Relevance" value={evaluation.relevance} />
      <ScoreBar label="Tone" value={evaluation.tone} />
      <div className={`eval-resolved ${evaluation.resolved ? "eval-yes" : "eval-no"}`}>
        {evaluation.resolved ? "Resolved this turn" : "Left customer without a path forward"}
      </div>
      {evaluation.rationale && <p className="eval-rationale">{evaluation.rationale}</p>}
      <div className="eval-judge">judged by {evaluation.model}</div>
    </div>
  );
}

const TABS = ["Trace", "Cost", "Evaluation"];

export default function Chat({ session, onLogout }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [lastResult, setLastResult] = useState(null);
  const [error, setError] = useState(null);
  const [activeTab, setActiveTab] = useState("Trace");
  const messagesEndRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = async (e) => {
    e.preventDefault();
    const text = input.trim();
    if (!text || sending) return;
    setInput("");
    setError(null);
    setMessages((m) => [...m, { role: "user", content: text }]);
    setSending(true);
    setLastResult(null);
    try {
      const result = await sendMessage(session.session_id, text);
      setMessages((m) => [...m, { role: "assistant", content: result.reply }]);
      setLastResult(result);
    } catch (err) {
      setError(err.message);
      setMessages((m) => [
        ...m,
        { role: "assistant", content: "(connection error — see panel)" },
      ]);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="chat-screen">
      <header className="chat-header">
        <div>
          <strong>{session.name}</strong>{" "}
          <span className="header-meta">
            {session.customer_id}
            {session.loyalty_tier ? ` · ${session.loyalty_tier}` : ""}
          </span>
        </div>
        <div className="header-right">
          {lastResult && (
            <span className="session-cost-chip" title="Cumulative LLM cost this session (reference pricing)">
              session {fmtCost(lastResult.session_total_cost_usd)}
            </span>
          )}
          <button className="logout-btn" onClick={onLogout}>Log out</button>
        </div>
      </header>

      <div className="chat-body">
        <div className="chat-column">
          <div className="messages">
            {messages.length === 0 && (
              <div className="empty-state">
                Ask about a booking, a delay, or a policy — try
                &ldquo;What&apos;s the status of booking BK4821?&rdquo;
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={`bubble bubble-${m.role}`}>
                {m.content}
              </div>
            ))}
            {sending && <div className="bubble bubble-assistant typing">thinking…</div>}
            <div ref={messagesEndRef} />
          </div>
          <form className="composer" onSubmit={handleSend}>
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Type a message…"
              disabled={sending}
            />
            <button type="submit" disabled={sending || !input.trim()}>Send</button>
          </form>
          {error && <div className="chat-error">Error: {error}</div>}
        </div>

        <div className="trace-column">
          <h2>Agent Activity</h2>
          {!lastResult && (
            <div className="empty-state">
              Each turn's agent path, MCP/KG calls, token costs, and guardrail
              verdicts will appear here as they run.
            </div>
          )}
          {lastResult && (
            <>
              <VerdictBanner
                label="Input Guardrail"
                verdict={lastResult.input_guardrail?.verdict}
                reason={lastResult.input_guardrail?.reason}
              />
              {lastResult.input_guardrail?.pii_found?.length > 0 && (
                <div className="verdict-banner verdict-flag">
                  <strong>PII redacted:</strong> {lastResult.input_guardrail.pii_found.join(", ")}
                </div>
              )}
              {lastResult.escalation_summary && (
                <div className="escalation-card">
                  <strong>Escalated to Nodal Officer</strong>
                  <p>{lastResult.escalation_summary}</p>
                </div>
              )}
              <VerdictBanner
                label="Output Guardrail — claims"
                verdict={lastResult.output_guardrail?.claims_verdict}
                reason={lastResult.output_guardrail?.claims_reason}
              />
              <VerdictBanner
                label="Output Guardrail — PII leak"
                verdict={lastResult.output_guardrail?.pii_verdict}
                reason={
                  lastResult.output_guardrail?.pii_leaked?.length
                    ? `leaked: ${lastResult.output_guardrail.pii_leaked.join(", ")}`
                    : null
                }
              />

              <div className="tab-bar">
                {TABS.map((tab) => (
                  <button
                    key={tab}
                    className={`tab-btn ${activeTab === tab ? "tab-active" : ""}`}
                    onClick={() => setActiveTab(tab)}
                  >
                    {tab}
                    {tab === "Cost" && lastResult.observability_summary && (
                      <span className="tab-badge">{fmtCost(lastResult.observability_summary.cost_usd)}</span>
                    )}
                  </button>
                ))}
              </div>

              {activeTab === "Trace" && (
                <div className="trace-list">
                  {lastResult.trace.map((entry, i) => (
                    <TraceEntry key={i} entry={entry} index={i} />
                  ))}
                </div>
              )}
              {activeTab === "Cost" && (
                <ObservabilityPanel
                  observability={lastResult.observability}
                  summary={lastResult.observability_summary}
                />
              )}
              {activeTab === "Evaluation" && (
                <EvaluationCard evaluation={lastResult.evaluation} />
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
