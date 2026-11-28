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
      <h2>AI Analyst (Phase 9 Preview)</h2>
      {unavailableMsg && (
        <div className="warn-box" role="status">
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
        <button type="submit" className="btn" disabled={loading || !question.trim()}>
          {loading ? "Asking..." : "Ask Analyst"}
        </button>
      </form>

      {response && (
        <div style={{ marginTop: "0.6rem" }}>
          <div className="chip-row">
            <span className="chip chip-present">
              Groundedness: {response.groundedness.passed ? "Verified" : "Unverified"}
            </span>
            <span className="chip">{response.model}</span>
          </div>
          <p>{response.answer}</p>
          {response.tool_calls.length > 0 && (
            <details>
              <summary>Tool calls ({response.tool_calls.length})</summary>
              <pre style={{ fontSize: "0.72rem", overflowX: "auto" }}>
                {JSON.stringify(response.tool_calls, null, 2)}
              </pre>
            </details>
          )}
        </div>
      )}
    </section>
  );
};
