import React, { useEffect, useRef, useState } from "react";
import {
  apiClient,
  GeoMineApiError,
  type AskResponse,
  type AskStreamEvent,
} from "../api/client";
import { idbDelete, idbGet, idbSet } from "../utils/storage";

interface AnalystPanelProps {
  selectedPoint?: { lat: number; lon: number } | null;
  selectedModel?: "baseline" | "logreg";
}

interface ChatTurn {
  id: string;
  question: string;
  response?: AskResponse;
}

const SUGGESTED_QUESTIONS: string[] = [
  "What is the prospectivity score near Cloncurry (-20.70, 140.50), and which components drive it?",
  "Give me the top 5 target cells at least 10 km from any known IOCG deposit and at least 20 km apart.",
  "What is our model's spatial CV AUC and capture@10%, and how does it compare to GA's map?",
  "Compare the region east of Tennant Creek to the region around Mount Isa.",
  "What drives the score near Tennant Creek (-19.65, 134.19)?",
  "How many drill holes support this cell?",
  "What is the copper price forecast for next year?",
  "How reliable is the high score at this cell?",
  "How does our score here compare to Geoscience Australia's map?",
  "What is the probability of finding an economic IOCG mine here?",
];

export const AnalystPanel: React.FC<AnalystPanelProps> = ({
  selectedPoint = null,
  selectedModel = "baseline",
}) => {
  const [question, setQuestion] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [loading, setLoading] = useState(false);
  const [streamQuestion, setStreamQuestion] = useState<string | null>(null);
  const [streamStatus, setStreamStatus] = useState<string>("");
  const [streamText, setStreamText] = useState<string>("");
  const [streamTools, setStreamTools] = useState<AskResponse["tool_calls"]>([]);
  const [showAllPrompts, setShowAllPrompts] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [lastFailedQuestion, setLastFailedQuestion] = useState<string | null>(null);
  const [hydrated, setHydrated] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const threadEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let active = true;
    void idbGet<{ conversationId: string | null; turns: ChatTurn[] }>("analyst_chat").then(
      (saved) => {
        if (!active) return;
        if (saved) {
          setConversationId(saved.conversationId ?? null);
          setTurns(Array.isArray(saved.turns) ? saved.turns : []);
        }
        setHydrated(true);
      }
    );
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    if (turns.length === 0 && !conversationId) {
      void idbDelete("analyst_chat");
    } else {
      void idbSet("analyst_chat", { conversationId, turns });
    }
  }, [hydrated, conversationId, turns]);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
  }, [turns, streamText, streamStatus, loading]);

  const submitQuestion = async (rawText: string) => {
    const trimmed = rawText.trim();
    if (!trimmed) return;

    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;

    setLoading(true);
    setStreamQuestion(trimmed);
    setStreamStatus("Thinking...");
    setStreamText("");
    setStreamTools([]);
    setShowAllPrompts(false);
    setErrorBanner(null);
    setLastFailedQuestion(null);

    const handleStreamEvent = (ev: AskStreamEvent) => {
      if (ev.type === "status") {
        setStreamStatus(ev.text);
      } else if (ev.type === "delta") {
        setStreamStatus("Generating response...");
        setStreamText((prev) => prev + ev.text);
      } else if (ev.type === "tool_start") {
        setStreamStatus(`Running ${ev.name}...`);
        setStreamText("");
      } else if (ev.type === "tool_done") {
        setStreamTools((prev) => [...prev, ev.record]);
      }
    };

    try {
      const payload = {
        conversation_id: conversationId ?? undefined,
        message: trimmed,
        context: {
          selected_point: selectedPoint ?? undefined,
          selected_model: selectedModel,
        },
      };
      const res = await apiClient.ask(payload, ctrl.signal, handleStreamEvent);
      setConversationId(res.conversation_id);
      setTurns((prev) => [
        ...prev,
        { id: `${res.conversation_id}-${prev.length + 1}`, question: trimmed, response: res },
      ]);
      setQuestion("");
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setErrorBanner("Request cancelled.");
      } else if (err instanceof GeoMineApiError && err.status === 503) {
        setErrorBanner(
          "The AI analyst is not available right now. The map and explanations still work."
        );
        setLastFailedQuestion(trimmed);
      } else if (err instanceof GeoMineApiError && err.status === 429) {
        setErrorBanner(err.message || "Rate limit reached. Please wait a minute before asking again.");
        setLastFailedQuestion(trimmed);
      } else {
        setErrorBanner(err instanceof Error ? err.message : "Analyst request failed.");
        setLastFailedQuestion(trimmed);
      }
    } finally {
      setLoading(false);
      setStreamQuestion(null);
      setStreamStatus("");
      setStreamText("");
      setStreamTools([]);
    }
  };

  const handleAsk = (e: React.FormEvent) => {
    e.preventDefault();
    void submitQuestion(question);
  };

  const handleClear = () => {
    abortRef.current?.abort();
    setConversationId(null);
    setTurns([]);
    setErrorBanner(null);
    setLastFailedQuestion(null);
    void idbDelete("analyst_chat");
  };

  const renderInline = (line: string): React.ReactNode[] => {
    const parts: React.ReactNode[] = [];
    const tokenRe = /(\*\*[^*]+\*\*|`[^`]+`)/g;
    let lastIndex = 0;
    let match: RegExpExecArray | null;
    let key = 0;
    while ((match = tokenRe.exec(line)) !== null) {
      if (match.index > lastIndex) {
        parts.push(line.slice(lastIndex, match.index));
      }
      const token = match[0];
      if (token.startsWith("**") && token.endsWith("**")) {
        parts.push(
          <strong key={key++} className="chat-strong">
            {token.slice(2, -2)}
          </strong>
        );
      } else if (token.startsWith("`") && token.endsWith("`")) {
        parts.push(
          <code key={key++} className="chat-code">
            {token.slice(1, -1)}
          </code>
        );
      }
      lastIndex = tokenRe.lastIndex;
    }
    if (lastIndex < line.length) {
      parts.push(line.slice(lastIndex));
    }
    return parts;
  };

  const renderFormattedAnswer = (text: string) => {
    const lines = text.split(/\r?\n/);
    const blocks: React.ReactNode[] = [];
    let listItems: string[] = [];
    let listOrdered = false;
    let key = 0;

    const flushList = () => {
      if (listItems.length === 0) return;
      const Tag = listOrdered ? "ol" : "ul";
      blocks.push(
        <Tag key={`list-${key++}`} className="chat-list">
          {listItems.map((item, idx) => (
            <li key={idx}>{renderInline(item)}</li>
          ))}
        </Tag>
      );
      listItems = [];
    };

    for (const rawLine of lines) {
      const trimmed = rawLine.trim();
      if (!trimmed) {
        flushList();
        continue;
      }

      const bulletMatch = /^[-*•]\s+(.+)$/.exec(trimmed);
      if (bulletMatch) {
        if (listItems.length > 0 && listOrdered) flushList();
        listOrdered = false;
        listItems.push(bulletMatch[1]);
        continue;
      }

      const numMatch = /^\d+[.)]\s+(.+)$/.exec(trimmed);
      if (numMatch) {
        if (listItems.length > 0 && !listOrdered) flushList();
        listOrdered = true;
        listItems.push(numMatch[1]);
        continue;
      }

      flushList();

      const headingMatch = /^#{1,3}\s+(.+)$/.exec(trimmed);
      if (headingMatch) {
        blocks.push(
          <div key={`h-${key++}`} className="chat-heading">
            {renderInline(headingMatch[1])}
          </div>
        );
        continue;
      }

      if (/^\*\*[^*]+\*\*$/.test(trimmed)) {
        blocks.push(
          <div key={`sh-${key++}`} className="chat-heading">
            {trimmed.slice(2, -2)}
          </div>
        );
        continue;
      }

      blocks.push(
        <p key={`p-${key++}`} className="chat-para">
          {renderInline(trimmed)}
        </p>
      );
    }

    flushList();
    return blocks;
  };

  const visiblePrompts = showAllPrompts ? SUGGESTED_QUESTIONS : SUGGESTED_QUESTIONS.slice(0, 4);

  return (
    <section className="panel-card chatbot-panel" aria-label="AI Mineral Analyst">
      {/* Sticky chat header */}
      <div className="chatbot-header">
        <div className="section-head" style={{ marginBottom: 0 }}>
          <div className="icon-badge teal" aria-hidden="true">
            ✦
          </div>
          <div>
            <h2>AI Mineral Analyst</h2>
            <span className="section-sub">
              {selectedPoint
                ? `Context: ${selectedPoint.lat.toFixed(4)}, ${selectedPoint.lon.toFixed(4)} (${selectedModel})`
                : `Model: ${selectedModel} · click map to set cell context`}
            </span>
          </div>
        </div>
        {turns.length > 0 && (
          <button
            type="button"
            className="btn"
            style={{ fontSize: "0.75rem", padding: "0.3rem 0.65rem" }}
            onClick={handleClear}
          >
            New chat
          </button>
        )}
      </div>

      {/* Scrollable chat thread */}
      <div className="chatbot-thread" aria-live="polite">
        {turns.length === 0 && !loading && (
          <div className="chatbot-welcome">
            <div className="chatbot-welcome-icon" aria-hidden="true">
              ✦
            </div>
            <div className="chatbot-welcome-title">How can I help with this region?</div>
            <div className="chatbot-welcome-sub">
              Every figure is verified against live GeoMine API tools. Try a prompt below or ask
              your own.
            </div>
            <div className="chatbot-starters" aria-label="Suggested questions">
              {visiblePrompts.map((q, i) => (
                <button
                  key={i}
                  type="button"
                  className="chatbot-starter-card"
                  onClick={() => {
                    setQuestion(q);
                    void submitQuestion(q);
                  }}
                >
                  <span className="chatbot-starter-tag">Q{i + 1}</span>
                  <span>{q}</span>
                </button>
              ))}
            </div>
            <button
              type="button"
              className="chatbot-more-btn"
              onClick={() => setShowAllPrompts((prev) => !prev)}
            >
              {showAllPrompts ? "Show fewer prompts" : "Show all 10 prompts"}
            </button>
          </div>
        )}

        {turns.map((t) => {
          const resp = t.response;
          if (!resp) return null;
          const g = resp.groundedness;
          const nFigs = g.n_numbers ?? 0;
          return (
            <div key={t.id} className="chatbot-turn">
              <div className="chatbot-msg-user">
                <div className="chatbot-user-bubble">{t.question}</div>
              </div>

              <div className="chatbot-msg-assistant">
                <div className="chatbot-avatar" aria-hidden="true">
                  ✦
                </div>
                <div className="chatbot-assistant-body">
                  <div className="chip-row" style={{ marginTop: 0, marginBottom: "0.35rem" }}>
                    {g.passed ? (
                      <span className="chip chip-present">
                        All {nFigs} figures verified against tool results
                      </span>
                    ) : (
                      <span className="chip chip-silent">
                        Unverified figures: {g.ungrounded_numbers.join(", ") || "fallback used"}
                      </span>
                    )}
                    <span className="chip">{resp.model}</span>
                    <span className="chip">{Math.round(resp.timings.total_ms)} ms</span>
                  </div>

                  <div className="chat-answer">{renderFormattedAnswer(resp.answer)}</div>

                  {resp.tool_calls.length > 0 && (
                    <details className="chat-tool-card">
                      <summary>Tool calls ({resp.tool_calls.length})</summary>
                      <ul style={{ margin: "0.35rem 0 0 1rem", padding: 0, fontSize: "0.72rem" }}>
                        {resp.tool_calls.map((tc, idx) => (
                          <li key={idx} style={{ marginBottom: "0.2rem" }}>
                            <strong>{tc.name}</strong> ({tc.status}, {tc.duration_ms} ms) —{" "}
                            <code>{JSON.stringify(tc.arguments)}</code>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </div>
              </div>
            </div>
          );
        })}

        {loading && streamQuestion && (
          <div className="chatbot-turn">
            <div className="chatbot-msg-user">
              <div className="chatbot-user-bubble">{streamQuestion}</div>
            </div>

            <div className="chatbot-msg-assistant">
              <div className="chatbot-avatar" aria-hidden="true">
                ✦
              </div>
              <div className="chatbot-assistant-body">
                <div className="stream-status-pill">
                  <span className="stream-pulse" aria-hidden="true" />
                  <span>{streamStatus || "Thinking..."}</span>
                </div>
                {streamTools.length > 0 && (
                  <div className="chip-row" style={{ marginTop: "0.35rem" }}>
                    {streamTools.map((tc, idx) => (
                      <span key={idx} className="chip chip-present">
                        ✓ {tc.name} ({tc.duration_ms} ms)
                      </span>
                    ))}
                  </div>
                )}
                {streamText && (
                  <div className="chat-answer">
                    {renderFormattedAnswer(streamText)}
                    <span className="stream-cursor" aria-hidden="true" />
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {errorBanner && (
          <div className="warn-box" role="status" style={{ margin: "0.25rem 0" }}>
            <div>{errorBanner}</div>
            {lastFailedQuestion && (
              <button
                type="button"
                className="btn"
                style={{ marginTop: "0.4rem" }}
                onClick={() => void submitQuestion(lastFailedQuestion)}
              >
                Retry
              </button>
            )}
          </div>
        )}

        <div ref={threadEndRef} />
      </div>

      {/* Sticky bottom ChatGPT-style composer */}
      <form className="chatbot-composer" onSubmit={handleAsk}>
        <label htmlFor="analyst-question" className="sr-only">
          Ask an exploration question
        </label>
        <div className="chatbot-input-box">
          <input
            id="analyst-question"
            type="text"
            maxLength={1000}
            placeholder="Message GeoMine Analyst..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
          <div className="chatbot-composer-actions">
            {loading ? (
              <button
                type="button"
                className="btn chatbot-cancel-btn"
                onClick={() => abortRef.current?.abort()}
              >
                Stop
              </button>
            ) : (
              <button
                type="submit"
                className="btn btn-primary chatbot-send-btn"
                disabled={!question.trim()}
              >
                Ask Analyst
              </button>
            )}
          </div>
        </div>
        <div className="chatbot-footnote">
          Grounded in GeoMine tools · scores are relative rankings, not probabilities.
        </div>
      </form>
    </section>
  );
};
