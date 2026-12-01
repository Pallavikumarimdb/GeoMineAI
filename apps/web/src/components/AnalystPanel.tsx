import React, { useEffect, useMemo, useRef, useState } from "react";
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
  memorySaved?: string;
}

interface ChatThread {
  id: string;
  title: string;
  conversationId: string | null;
  turns: ChatTurn[];
  createdAt: number;
  updatedAt: number;
}

interface MemoryItem {
  id: string;
  text: string;
  createdAt: number;
  source: "auto" | "user";
}

interface AnalystMemoryState {
  enabled: boolean;
  referenceHistory: boolean;
  items: MemoryItem[];
}

interface SavedThreadsPayload {
  activeThreadId: string | null;
  threads: ChatThread[];
}

const THREADS_STORAGE_KEY = "analyst_threads_v2";
const MEMORY_STORAGE_KEY = "analyst_memory_v1";
const LEGACY_CHAT_KEY = "analyst_chat";
const MAX_SAVED_THREADS = 30;
const MAX_MEMORY_ITEMS = 20;

const DEFAULT_MEMORY_STATE: AnalystMemoryState = {
  enabled: true,
  referenceHistory: true,
  items: [],
};

interface PromptStarter {
  title: string;
  tag: string;
  question: string;
}

const SUGGESTED_QUESTIONS: PromptStarter[] = [
  {
    title: "Cloncurry drivers",
    tag: "Explain",
    question:
      "What is the prospectivity score near Cloncurry (-20.70, 140.50), and which components drive it?",
  },
  {
    title: "Top 5 spaced targets",
    tag: "Targets",
    question:
      "Give me the top 5 target cells at least 10 km from any known IOCG deposit and at least 20 km apart.",
  },
  {
    title: "Spatial CV vs GA maps",
    tag: "Validation",
    question:
      "What is our model's spatial CV AUC and capture@10%, and how does it compare to GA's map?",
  },
  {
    title: "East Tennant vs Mt Isa",
    tag: "Compare",
    question: "Compare the region east of Tennant Creek to the region around Mount Isa.",
  },
  {
    title: "Tennant Creek drivers",
    tag: "Explain",
    question: "What drives the score near Tennant Creek (-19.65, 134.19)?",
  },
  {
    title: "Drill-hole support",
    tag: "Scope",
    question: "How many drill holes support this cell?",
  },
  {
    title: "Copper price forecast",
    tag: "Scope",
    question: "What is the copper price forecast for next year?",
  },
  {
    title: "Cell reliability",
    tag: "Coverage",
    question: "How reliable is the high score at this cell?",
  },
  {
    title: "Compare to GA map",
    tag: "Compare",
    question: "How does our score here compare to Geoscience Australia's map?",
  },
  {
    title: "Deposit probability?",
    tag: "Guardrail",
    question: "What is the probability of finding an economic IOCG mine here?",
  },
];

function makeId(prefix: string): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function makeThreadTitle(question: string): string {
  const clean = question.replace(/\s+/g, " ").trim();
  if (clean.length <= 44) return clean || "New chat";
  return `${clean.slice(0, 41)}...`;
}

function formatRelativeTime(ts: number): string {
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return "Just now";
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  const days = Math.floor(diffSec / 86400);
  if (days < 7) return `${days}d ago`;
  return new Date(ts).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function extractMemoryNote(text: string): string | null {
  const trimmed = text.trim();
  if (!trimmed) return null;
  if (
    trimmed.endsWith("?") &&
    !/^(?:remember|keep in mind|note that|save (?:this )?to memory)\b/i.test(trimmed)
  ) {
    return null;
  }
  const explicit =
    /^(?:please\s+)?(?:remember(?:\s+that|\s+to)?|keep\s+in\s+mind(?:\s+that)?|note\s+that|save\s+(?:this\s+)?to\s+memory[:\s]*|from\s+now\s+on[,\s]*)\s+(.+)$/i.exec(
      trimmed
    );
  if (explicit && explicit[1].trim().length >= 4) {
    return explicit[1].replace(/[.?!]+$/, "").trim().slice(0, 200);
  }
  const pref =
    /^(?:i\s+prefer|my\s+(?:focus|interest|target\s+district|preferred\s+model)\s+is)\s+(.+)$/i.exec(
      trimmed
    );
  if (pref && pref[1].trim().length >= 4) {
    return trimmed.replace(/[.?!]+$/, "").trim().slice(0, 200);
  }
  return null;
}

function summarizeThreadForContext(thread: ChatThread): string {
  const recentQs = thread.turns
    .slice(-3)
    .map((t) => t.question.replace(/\s+/g, " ").trim().slice(0, 110))
    .join(" | ");
  return `Chat "${thread.title}" (${formatRelativeTime(thread.updatedAt)}, ${thread.turns.length} turns) — questions: ${recentQs}`;
}

export const AnalystPanel: React.FC<AnalystPanelProps> = ({
  selectedPoint = null,
  selectedModel = "baseline",
}) => {
  const [question, setQuestion] = useState("");
  const [threads, setThreads] = useState<ChatThread[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [memory, setMemory] = useState<AnalystMemoryState>(DEFAULT_MEMORY_STATE);
  const [drawer, setDrawer] = useState<"none" | "history" | "memory">("none");
  const [memoryDraft, setMemoryDraft] = useState("");
  const [copiedTurnId, setCopiedTurnId] = useState<string | null>(null);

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
  const silentAbortRef = useRef(false);
  const copyTimerRef = useRef<number | null>(null);
  const threadEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    return () => {
      silentAbortRef.current = true;
      abortRef.current?.abort();
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const activeThread = useMemo(
    () => threads.find((t) => t.id === activeThreadId) ?? null,
    [threads, activeThreadId]
  );
  const turns = useMemo(() => activeThread?.turns ?? [], [activeThread]);
  const conversationId = activeThread?.conversationId ?? null;

  useEffect(() => {
    let active = true;
    void Promise.all([
      idbGet<SavedThreadsPayload>(THREADS_STORAGE_KEY),
      idbGet<{ conversationId: string | null; turns: ChatTurn[] }>(LEGACY_CHAT_KEY),
      idbGet<AnalystMemoryState>(MEMORY_STORAGE_KEY),
    ]).then(([savedThreads, legacyChat, savedMemory]) => {
      if (!active) return;
      if (savedThreads && Array.isArray(savedThreads.threads)) {
        setThreads(savedThreads.threads);
        setActiveThreadId(savedThreads.activeThreadId ?? null);
      } else if (legacyChat && Array.isArray(legacyChat.turns) && legacyChat.turns.length > 0) {
        const now = Date.now();
        const migrated: ChatThread = {
          id: makeId("thread"),
          title: makeThreadTitle(legacyChat.turns[0]?.question ?? "Previous chat"),
          conversationId: legacyChat.conversationId ?? null,
          turns: legacyChat.turns,
          createdAt: now,
          updatedAt: now,
        };
        setThreads([migrated]);
        setActiveThreadId(migrated.id);
      }

      if (savedMemory && Array.isArray(savedMemory.items)) {
        setMemory({
          enabled: savedMemory.enabled ?? true,
          referenceHistory: savedMemory.referenceHistory ?? true,
          items: savedMemory.items,
        });
      }
      setHydrated(true);
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    if (threads.length === 0) {
      void idbDelete(THREADS_STORAGE_KEY);
    } else {
      void idbSet<SavedThreadsPayload>(THREADS_STORAGE_KEY, {
        activeThreadId,
        threads: threads.slice(0, MAX_SAVED_THREADS),
      });
    }
  }, [hydrated, activeThreadId, threads]);

  useEffect(() => {
    if (!hydrated) return;
    void idbSet<AnalystMemoryState>(MEMORY_STORAGE_KEY, memory);
  }, [hydrated, memory]);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
  }, [turns, streamText, streamStatus, loading, activeThreadId]);

  const submitQuestion = async (rawText: string) => {
    const trimmed = rawText.trim();
    if (!trimmed) return;

    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;

    const targetThreadId = activeThread?.id ?? null;
    const priorTurns = activeThread?.turns ?? [];
    const priorConvId = activeThread?.conversationId ?? null;

    let updatedMemoryItems = memory.items;
    let newlySavedNote: string | undefined;
    if (memory.enabled) {
      const candidate = extractMemoryNote(trimmed);
      if (
        candidate &&
        !memory.items.some((item) => item.text.toLowerCase() === candidate.toLowerCase())
      ) {
        const newMem: MemoryItem = {
          id: makeId("mem"),
          text: candidate,
          createdAt: Date.now(),
          source: "auto",
        };
        updatedMemoryItems = [newMem, ...memory.items].slice(0, MAX_MEMORY_ITEMS);
        newlySavedNote = candidate;
        setMemory((prev) => ({ ...prev, items: updatedMemoryItems }));
      }
    }

    const historyPayload = priorTurns.slice(-16).flatMap((t) => {
      const msgs: Array<{ role: "user" | "assistant"; content: string }> = [
        { role: "user", content: t.question },
      ];
      if (t.response?.answer) {
        msgs.push({ role: "assistant", content: t.response.answer });
      }
      return msgs;
    });

    const memoryNotesPayload = memory.enabled
      ? updatedMemoryItems.map((m) => m.text)
      : undefined;

    const previousChatsPayload = memory.referenceHistory
      ? threads
        .filter((t) => t.id !== targetThreadId && t.turns.length > 0)
        .slice(0, 6)
        .map(summarizeThreadForContext)
      : undefined;

    setLoading(true);
    silentAbortRef.current = false;
    setQuestion("");
    setDrawer("none");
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
        conversation_id: priorConvId ?? undefined,
        message: trimmed,
        context: {
          selected_point: selectedPoint ?? undefined,
          selected_model: selectedModel,
          ...(memoryNotesPayload && memoryNotesPayload.length > 0
            ? { memory_notes: memoryNotesPayload }
            : {}),
          ...(previousChatsPayload && previousChatsPayload.length > 0
            ? { previous_chats: previousChatsPayload }
            : {}),
        },
        ...(historyPayload.length > 0 ? { history: historyPayload } : {}),
      };
      const res = await apiClient.ask(payload, ctrl.signal, handleStreamEvent);
      const now = Date.now();
      const newTurn: ChatTurn = {
        id: `${res.conversation_id}-${priorTurns.length + 1}-${now}`,
        question: trimmed,
        response: res,
        ...(newlySavedNote ? { memorySaved: newlySavedNote } : {}),
      };

      if (targetThreadId) {
        setThreads((prev) => {
          const existing = prev.find((t) => t.id === targetThreadId);
          if (!existing) {
            const created: ChatThread = {
              id: targetThreadId,
              title: makeThreadTitle(trimmed),
              conversationId: res.conversation_id,
              turns: [newTurn],
              createdAt: now,
              updatedAt: now,
            };
            return [created, ...prev].slice(0, MAX_SAVED_THREADS);
          }
          const updated: ChatThread = {
            ...existing,
            conversationId: res.conversation_id,
            turns: [...existing.turns, newTurn],
            updatedAt: now,
          };
          return [updated, ...prev.filter((t) => t.id !== targetThreadId)].slice(
            0,
            MAX_SAVED_THREADS
          );
        });
      } else {
        const newThreadId = makeId("thread");
        const created: ChatThread = {
          id: newThreadId,
          title: makeThreadTitle(trimmed),
          conversationId: res.conversation_id,
          turns: [newTurn],
          createdAt: now,
          updatedAt: now,
        };
        setThreads((prev) => [created, ...prev].slice(0, MAX_SAVED_THREADS));
        setActiveThreadId(newThreadId);
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        if (!silentAbortRef.current) {
          setErrorBanner("Request cancelled.");
        }
        silentAbortRef.current = false;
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

  const handleNewChat = () => {
    silentAbortRef.current = true;
    abortRef.current?.abort();
    setActiveThreadId(null);
    setDrawer("none");
    setErrorBanner(null);
    setLastFailedQuestion(null);
    setQuestion("");
  };

  const handleSelectThread = (threadId: string) => {
    silentAbortRef.current = true;
    abortRef.current?.abort();
    setActiveThreadId(threadId);
    setDrawer("none");
    setErrorBanner(null);
    setLastFailedQuestion(null);
  };

  const handleDeleteThread = (threadId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setThreads((prev) => prev.filter((t) => t.id !== threadId));
    if (activeThreadId === threadId) {
      setActiveThreadId(null);
    }
  };

  const handleClearAllThreads = () => {
    abortRef.current?.abort();
    setThreads([]);
    setActiveThreadId(null);
    setDrawer("none");
    void idbDelete(LEGACY_CHAT_KEY);
  };

  const handleAddMemory = (e: React.FormEvent) => {
    e.preventDefault();
    const clean = memoryDraft.trim().slice(0, 200);
    if (!clean) return;
    if (memory.items.some((i) => i.text.toLowerCase() === clean.toLowerCase())) {
      setMemoryDraft("");
      return;
    }
    const item: MemoryItem = {
      id: makeId("mem"),
      text: clean,
      createdAt: Date.now(),
      source: "user",
    };
    setMemory((prev) => ({
      ...prev,
      enabled: true,
      items: [item, ...prev.items].slice(0, MAX_MEMORY_ITEMS),
    }));
    setMemoryDraft("");
  };

  const handleDeleteMemory = (id: string) => {
    setMemory((prev) => ({ ...prev, items: prev.items.filter((i) => i.id !== id) }));
  };

  const handleCopyAnswer = (turnId: string, text: string) => {
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      void navigator.clipboard.writeText(text);
    }
    if (copyTimerRef.current !== null) {
      window.clearTimeout(copyTimerRef.current);
    }
    setCopiedTurnId(turnId);
    copyTimerRef.current = window.setTimeout(() => {
      setCopiedTurnId((curr) => (curr === turnId ? null : curr));
      copyTimerRef.current = null;
    }, 1500);
  };

  const renderInline = (line: string): React.ReactNode[] => {
    const parts: React.ReactNode[] = [];
    const tokenRe = /(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`|\[[^\]]+\]\(https?:\/\/[^)]+\))/g;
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
      } else if (token.startsWith("*") && token.endsWith("*") && token.length > 2) {
        parts.push(<em key={key++}>{token.slice(1, -1)}</em>);
      } else if (token.startsWith("`") && token.endsWith("`")) {
        parts.push(
          <code key={key++} className="chat-code">
            {token.slice(1, -1)}
          </code>
        );
      } else if (token.startsWith("[")) {
        const linkMatch = /^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/.exec(token);
        if (linkMatch) {
          parts.push(
            <a
              key={key++}
              href={linkMatch[2]}
              target="_blank"
              rel="noreferrer"
              className="chat-link"
            >
              {linkMatch[1]}
            </a>
          );
        } else {
          parts.push(token);
        }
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
    let tableLines: string[] = [];
    let inCode = false;
    let codeLines: string[] = [];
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

    const parseTableRow = (row: string): string[] =>
      row
        .trim()
        .replace(/^\|/, "")
        .replace(/\|$/, "")
        .split("|")
        .map((c) => c.trim());

    const isTableSep = (row: string): boolean =>
      /^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?$/.test(row.trim());

    const flushTable = () => {
      if (tableLines.length === 0) return;
      if (tableLines.length >= 2 && isTableSep(tableLines[1])) {
        const headers = parseTableRow(tableLines[0]);
        const bodyRows = tableLines.slice(2).map(parseTableRow);
        blocks.push(
          <div key={`tbl-${key++}`} className="chat-table-wrap">
            <table className="chat-table">
              <thead>
                <tr>
                  {headers.map((h, i) => (
                    <th key={i}>{renderInline(h)}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {bodyRows.map((cells, rIdx) => (
                  <tr key={rIdx}>
                    {headers.map((_, cIdx) => (
                      <td key={cIdx}>{renderInline(cells[cIdx] ?? "")}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      } else {
        for (const tl of tableLines) {
          blocks.push(
            <p key={`tp-${key++}`} className="chat-para">
              {renderInline(tl)}
            </p>
          );
        }
      }
      tableLines = [];
    };

    const flushCode = () => {
      if (codeLines.length === 0) return;
      blocks.push(
        <pre key={`code-${key++}`} className="chat-pre">
          <code>{codeLines.join("\n")}</code>
        </pre>
      );
      codeLines = [];
    };

    for (const rawLine of lines) {
      const trimmed = rawLine.trim();

      if (trimmed.startsWith("```")) {
        flushList();
        flushTable();
        if (inCode) {
          flushCode();
          inCode = false;
        } else {
          inCode = true;
        }
        continue;
      }
      if (inCode) {
        codeLines.push(rawLine);
        continue;
      }

      if (/^\|.+\|$/.test(trimmed) || (tableLines.length > 0 && /^\|.*\|$/.test(trimmed))) {
        flushList();
        tableLines.push(trimmed);
        continue;
      }
      flushTable();

      if (!trimmed) {
        flushList();
        continue;
      }

      if (/^(?:[-*_]){3,}$/.test(trimmed)) {
        flushList();
        blocks.push(<hr key={`hr-${key++}`} className="chat-hr" />);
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

      const rankMatch = /^(#\d+\s+.+)$/.exec(trimmed);
      if (rankMatch) {
        if (listItems.length > 0 && listOrdered) flushList();
        listOrdered = false;
        listItems.push(rankMatch[1]);
        continue;
      }

      flushList();

      const quoteMatch = /^>\s*(.+)$/.exec(trimmed);
      if (quoteMatch) {
        blocks.push(
          <blockquote key={`bq-${key++}`} className="chat-quote">
            {renderInline(quoteMatch[1])}
          </blockquote>
        );
        continue;
      }

      const headingMatch = /^#{1,6}\s+(.+)$/.exec(trimmed);
      if (headingMatch) {
        blocks.push(
          <div key={`h-${key++}`} className="chat-heading">
            {renderInline(headingMatch[1])}
          </div>
        );
        continue;
      }

      if (/^\*\*[^*]+\*\*:?$/.test(trimmed)) {
        const inner = trimmed.endsWith(":")
          ? trimmed.slice(2, -3) + ":"
          : trimmed.slice(2, -2);
        blocks.push(
          <div key={`sh-${key++}`} className="chat-heading">
            {inner}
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

    flushCode();
    flushTable();
    flushList();
    return blocks;
  };

  const visiblePrompts = showAllPrompts ? SUGGESTED_QUESTIONS : SUGGESTED_QUESTIONS.slice(0, 4);
  const otherSavedThreadsCount = threads.filter((t) => t.id !== activeThreadId).length;

  return (
    <section className="panel-card chatbot-panel" aria-label="AI Mineral Analyst">
      {/* Sticky chat header */}
      <div className="chatbot-header">
        <div className="section-head" style={{ marginBottom: 0, minWidth: 0 }}>
          <div className="icon-badge copper" aria-hidden="true">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polygon points="12 2 19 21 12 17 5 21 12 2" />
            </svg>
          </div>
          <div style={{ minWidth: 0 }}>
            <h2>AI Mineral Analyst</h2>
            <span className="section-sub">
              {selectedPoint
                ? `${selectedPoint.lat.toFixed(4)}, ${selectedPoint.lon.toFixed(4)} · ${selectedModel}`
                : `${selectedModel} · select a cell on map`}
            </span>
          </div>
        </div>
        <div className="chatbot-header-actions">
          <button
            type="button"
            className={`btn chatbot-hdr-btn${drawer === "history" ? " active" : ""}`}
            aria-expanded={drawer === "history"}
            onClick={() => setDrawer((d) => (d === "history" ? "none" : "history"))}
            title="Previous chats"
          >
            History{threads.length > 0 ? ` (${threads.length})` : ""}
          </button>
          <button
            type="button"
            className={`btn chatbot-hdr-btn${drawer === "memory" ? " active" : ""}`}
            aria-expanded={drawer === "memory"}
            onClick={() => setDrawer((d) => (d === "memory" ? "none" : "memory"))}
            title="Saved memories & cross-chat context"
          >
            Memory{memory.items.length > 0 ? ` (${memory.items.length})` : ""}
          </button>
          {turns.length > 0 && (
            <button
              type="button"
              className="btn chatbot-hdr-btn"
              onClick={handleNewChat}
              title="Start a new chat (current chat stays in History)"
            >
              New chat
            </button>
          )}
        </div>
      </div>

      {/* Collapsible History Drawer */}
      {drawer === "history" && (
        <div className="chatbot-drawer" role="region" aria-label="Chat history">
          <div className="chatbot-drawer-head">
            <span>Previous Chats ({threads.length})</span>
            <div style={{ display: "flex", gap: "0.35rem", alignItems: "center" }}>
              {threads.length > 0 && (
                <button
                  type="button"
                  className="chatbot-drawer-link"
                  onClick={handleClearAllThreads}
                >
                  Clear all
                </button>
              )}
              <button
                type="button"
                className="chatbot-drawer-close"
                aria-label="Close history"
                onClick={() => setDrawer("none")}
              >
                ×
              </button>
            </div>
          </div>
          {threads.length === 0 ? (
            <div className="chatbot-drawer-empty">
              No saved chats yet. Your conversations are stored locally and appear here.
            </div>
          ) : (
            <div className="chatbot-history-list">
              {threads.map((t) => {
                const isActive = t.id === activeThreadId;
                return (
                  <div
                    key={t.id}
                    className={`chatbot-history-item${isActive ? " active" : ""}`}
                  >
                    <button
                      type="button"
                      className="chatbot-history-select"
                      onClick={() => handleSelectThread(t.id)}
                    >
                      <span className="chatbot-history-title">{t.title}</span>
                      <span className="chatbot-history-meta">
                        {t.turns.length} {t.turns.length === 1 ? "turn" : "turns"} ·{" "}
                        {formatRelativeTime(t.updatedAt)}
                      </span>
                    </button>
                    <button
                      type="button"
                      className="chatbot-history-del"
                      aria-label={`Delete chat ${t.title}`}
                      onClick={(e) => handleDeleteThread(t.id, e)}
                    >
                      ×
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Collapsible Memory Drawer */}
      {drawer === "memory" && (
        <div className="chatbot-drawer" role="region" aria-label="Analyst memory">
          <div className="chatbot-drawer-head">
            <span>Analyst Memory</span>
            <button
              type="button"
              className="chatbot-drawer-close"
              aria-label="Close memory"
              onClick={() => setDrawer("none")}
            >
              ×
            </button>
          </div>

          <div className="chatbot-memory-toggles">
            <label className="chatbot-toggle-row">
              <input
                type="checkbox"
                checked={memory.enabled}
                onChange={(e) =>
                  setMemory((prev) => ({ ...prev, enabled: e.target.checked }))
                }
              />
              <span>Reference saved memories</span>
            </label>
            <label className="chatbot-toggle-row">
              <input
                type="checkbox"
                checked={memory.referenceHistory}
                onChange={(e) =>
                  setMemory((prev) => ({ ...prev, referenceHistory: e.target.checked }))
                }
              />
              <span>Reference previous chats ({otherSavedThreadsCount})</span>
            </label>
          </div>

          <form className="chatbot-memory-form" onSubmit={handleAddMemory}>
            <input
              type="text"
              maxLength={200}
              placeholder='Add memory (e.g. "Focus on Cloncurry")'
              value={memoryDraft}
              onChange={(e) => setMemoryDraft(e.target.value)}
            />
            <button type="submit" className="btn chatbot-hdr-btn" disabled={!memoryDraft.trim()}>
              Save
            </button>
          </form>

          {memory.items.length === 0 ? (
            <div className="chatbot-drawer-empty">
              No saved memories yet. Add one above or tell the analyst &ldquo;Remember that...&rdquo;.
            </div>
          ) : (
            <div className="chatbot-memory-list">
              {memory.items.map((item) => (
                <div key={item.id} className="chatbot-memory-item">
                  <span className="chatbot-memory-text">{item.text}</span>
                  <button
                    type="button"
                    className="chatbot-history-del"
                    aria-label={`Delete memory ${item.text}`}
                    onClick={() => handleDeleteMemory(item.id)}
                  >
                    ×
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Scrollable chat thread */}
      <div className="chatbot-thread" aria-live={loading ? "off" : "polite"}>
        {turns.length === 0 && !loading && (
          <div className="chatbot-welcome">
            <div className="chatbot-welcome-head">
              <div className="chatbot-welcome-badge" aria-hidden="true">
                GM
              </div>
              <div>
                <div className="chatbot-welcome-title">Mineral Exploration Analyst</div>
                <div className="chatbot-welcome-sub">
                  Grounded in live GeoMine API tools · click any cell or start below.
                </div>
              </div>
            </div>
            {(memory.items.length > 0 || (memory.referenceHistory && threads.length > 0)) && (
              <div className="chatbot-memory-status">
                {memory.enabled && memory.items.length > 0
                  ? `${memory.items.length} saved ${memory.items.length === 1 ? "memory" : "memories"}`
                  : "Memory active"}
                {memory.referenceHistory && threads.length > 0
                  ? ` · ${threads.length} previous ${threads.length === 1 ? "chat" : "chats"} linked`
                  : ""}
              </div>
            )}
            <div className="chatbot-starters" aria-label="Suggested questions">
              {visiblePrompts.map((item, i) => (
                <button
                  key={i}
                  type="button"
                  className="chatbot-starter-card"
                  onClick={() => {
                    setQuestion(item.question);
                    void submitQuestion(item.question);
                  }}
                >
                  <div className="chatbot-starter-top">
                    <span className="chatbot-starter-title">{item.title}</span>
                    <span className="chatbot-starter-tag">{item.tag}</span>
                  </div>
                  <span className="chatbot-starter-preview">{item.question}</span>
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

              {t.memorySaved && (
                <div className="chatbot-memory-updated">
                  Memory updated: {t.memorySaved}
                </div>
              )}

              <div className="chatbot-msg-assistant">
                <div className="chatbot-avatar" aria-hidden="true">
                  GM
                </div>
                <div className="chatbot-assistant-body">
                  <div className="chip-row" style={{ marginTop: 0, marginBottom: "0.4rem" }}>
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
                    <button
                      type="button"
                      className="chatbot-copy-btn"
                      onClick={() => handleCopyAnswer(t.id, resp.answer)}
                    >
                      {copiedTurnId === t.id ? "Copied" : "Copy"}
                    </button>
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
                GM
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
            placeholder={
              turns.length > 0 ? "Ask a follow-up..." : "Message GeoMine Analyst..."
            }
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
          {conversationId || memory.enabled || memory.referenceHistory
            ? "Context & memory active · grounded in GeoMine tools."
            : "Grounded in GeoMine tools · scores are relative rankings, not probabilities."}
        </div>
      </form>
    </section>
  );
};
