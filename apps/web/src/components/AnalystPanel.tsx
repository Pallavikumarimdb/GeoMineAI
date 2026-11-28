import React, { useState } from "react";
import { apiClient, GeoMineApiError, type AskResponse } from "../api/client";

export const AnalystPanel: React.FC = () => {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [response, setResponse] = useState<AskResponse | null>(null);
  const [unavailableMsg, setUnavailableMsg] = useState<string | null>(
    "The AI analyst is not available right now. The map and explanations still work."
  );

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    try {
      const res = await apiClient.ask(question.trim());
      setResponse(res);
      setUnavailableMsg(null);
    } catch (err) {
      if (err instanceof GeoMineApiError && err.status === 503) {
        setUnavailableMsg(
          "The AI analyst is not available right now. The map and explanations still work."
        );
      } else {
        setUnavailableMsg(err instanceof Error ? err.message : "Analyst request failed.");
      }
      setResponse(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="panel-card" aria-label="AI Mineral Analyst">
      <div className="section-head">
        <div className="icon-badge teal" aria-hidden="true">
          ✦
        </div>
        <div>
          <h2>AI Analyst (Phase 9 Preview)</h2>
          <span className="section-sub">Grounded mineral-system assistant</span>
        </div>
      </div>

      <div className="chat-shell">
        <div className="chat-bubble-assistant">
          Click any cell on the map or pick a ranked target to inspect its mineral-system drivers.
          Once Phase 9 is enabled, you can ask questions grounded directly in cell artifacts.
        </div>

        {unavailableMsg && (
          <div className="warn-box" role="status" style={{ margin: 0 }}>
            {unavailableMsg}
          </div>
        )}

        <form onSubmit={handleAsk}>
          <div className="field-row">
            <label htmlFor="analyst-question">Ask an exploration question</label>
            <input
              id="analyst-question"
              type="text"
              placeholder="e.g. Why does Tennant Creek rank high?"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
            />
          </div>
          <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={loading || !question.trim()}>
            {loading ? "Asking..." : "Ask Analyst"}
          </button>
        </form>

        {response && (
          <div className="chat-bubble-assistant">
            <div className="chip-row" style={{ marginTop: 0 }}>
              <span className="chip chip-present">
                Groundedness: {response.groundedness.passed ? "Verified" : "Unverified"}
              </span>
              <span className="chip">{response.model}</span>
            </div>
            <p style={{ margin: "0.35rem 0" }}>{response.answer}</p>
            {response.tool_calls.length > 0 && (
              <details className="chat-tool-card">
                <summary>Tool calls ({response.tool_calls.length})</summary>
                <pre style={{ fontSize: "0.7rem", overflowX: "auto", margin: "0.35rem 0 0" }}>
                  {JSON.stringify(response.tool_calls, null, 2)}
                </pre>
              </details>
            )}
          </div>
        )}
      </div>
    </section>
  );
};
