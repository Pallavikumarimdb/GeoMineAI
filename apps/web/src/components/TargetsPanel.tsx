import React, { useEffect, useRef, useState } from "react";
import type { TargetItem, TargetsResponse } from "../api/client";
import { ErrorState } from "./ErrorState";

interface TargetsPanelProps {
  data: TargetsResponse | null;
  n: number;
  minKm: number;
  onChangeParams: (n: number, minKm: number) => void;
  onSelectTarget: (t: TargetItem) => void;
  selectedCellId: string | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

const cleanTargetReason = (text: string) =>
  text
    .split("; ")
    .map((part) => part.replace(/\s*\([^()]*[+-]\d+(?:\.\d+)?\)\s*$/, "").trim())
    .join(" · ");

export const TargetsPanel: React.FC<TargetsPanelProps> = ({
  data,
  n,
  minKm,
  onChangeParams,
  onSelectTarget,
  selectedCellId,
  loading,
  error,
  onRetry,
}) => {
  const [nInput, setNInput] = useState(String(n));
  const [kmInput, setKmInput] = useState(String(minKm));
  const btnRefs = useRef<Array<HTMLButtonElement | null>>([]);

  useEffect(() => {
    setNInput(String(n));
  }, [n]);

  useEffect(() => {
    setKmInput(String(minKm));
  }, [minKm]);

  const handleApply = (e: React.FormEvent) => {
    e.preventDefault();
    const parsedN = Number.parseInt(nInput, 10);
    const parsedKm = Number.parseFloat(kmInput);
    const nextN = Number.isFinite(parsedN) ? Math.min(20, Math.max(1, parsedN)) : n;
    const nextKm = Number.isFinite(parsedKm) ? Math.min(200, Math.max(0, parsedKm)) : minKm;
    setNInput(String(nextN));
    setKmInput(String(nextKm));
    onChangeParams(nextN, nextKm);
  };

  const handleKeyDown = (idx: number, e: React.KeyboardEvent<HTMLButtonElement>) => {
    const total = data?.targets.length ?? 0;
    if (total === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      btnRefs.current[(idx + 1) % total]?.focus();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      btnRefs.current[(idx - 1 + total) % total]?.focus();
    }
  };

  return (
    <section className="panel-card" aria-label="Ranked exploration targets">
      <div className="section-head">
        <div className="icon-badge emerald" aria-hidden="true">
          ◎
        </div>
        <div>
          <h2>Top Targets</h2>
          <span className="section-sub">Ranked cells, not drill recommendations</span>
        </div>
      </div>

      <form onSubmit={handleApply}>
        <div className="filters-row">
          <div className="field-row">
            <label htmlFor="targets-n">Count (1–20)</label>
            <input
              id="targets-n"
              type="number"
              min={1}
              max={20}
              value={nInput}
              onChange={(e) => setNInput(e.target.value)}
            />
          </div>
          <div className="field-row">
            <label htmlFor="targets-min-km">Min km from known</label>
            <input
              id="targets-min-km"
              type="number"
              min={0}
              max={200}
              value={kmInput}
              onChange={(e) => setKmInput(e.target.value)}
            />
          </div>
        </div>
        <button
          type="submit"
          className="btn btn-amber"
          style={{ width: "100%", marginBottom: "0.85rem" }}
        >
          Update targets
        </button>
      </form>

      {loading && (
        <div aria-label="Loading targets">
          <div className="skeleton" />
          <div className="skeleton" />
        </div>
      )}

      {!loading && error && <ErrorState message={error} onRetry={onRetry} />}

      {!loading && !error && data && data.targets.length === 0 && (
        <div className="warn-box" role="status">
          {data.message ?? "No targets matched your filters."}
        </div>
      )}

      {!loading && !error && data && data.targets.length > 0 && (
        <div>
          <div className="target-summary">
            {data.targets.length} targets · {data.districts_represented.join(", ")}
          </div>
          <div role="list" aria-label="Target list">
            {data.targets.map((t, idx) => (
              <button
                key={t.cell_id}
                ref={(el) => {
                  btnRefs.current[idx] = el;
                }}
                type="button"
                className="target-btn"
                aria-current={selectedCellId === t.cell_id ? "true" : undefined}
                onClick={() => onSelectTarget(t)}
                onKeyDown={(e) => handleKeyDown(idx, e)}
              >
                <div className="target-top">
                  <span className="target-name">
                    <span className="rank-badge">#{t.rank}</span>
                    <span>{t.district}</span>
                  </span>
                  <span className="target-score">
                    {t.score.toFixed(1)} · Percentile {t.percentile.toFixed(1)}
                  </span>
                </div>
                <div className="target-reason">{cleanTargetReason(t.reason)}</div>
                {t.components && (
                  <div className="target-comp-grid" aria-label="Component scores">
                    {(
                      [
                        ["S", t.components.source, "#22d3ee"],
                        ["E", t.components.energy, "#f59e0b"],
                        ["P", t.components.pathway, "#a78bfa"],
                        ["D", t.components.deposition, "#34d399"],
                      ] as const
                    ).map(([abbr, val, clr]) => (
                      <div key={abbr} className="target-comp-chip">
                        <span className="target-comp-lbl">{abbr}</span>
                        <div className="target-comp-track" aria-hidden="true">
                          <div
                            className="target-comp-fill"
                            style={{ width: `${Math.min(100, val * 100)}%`, background: clr }}
                          />
                        </div>
                        <span className="target-comp-val">{val.toFixed(2)}</span>
                      </div>
                    ))}
                  </div>
                )}
                <div className="target-meta">
                  Nearest deposit:{" "}
                  {t.nearest_known_deposit
                    ? `${t.nearest_known_deposit.name} (${t.nearest_known_deposit.distance_km} km)`
                    : "N/A"}{" "}
                  · coverage: {t.confidence}
                </div>
                {t.evidence_bases_present && t.evidence_bases_present.length > 0 && (
                  <div className="chip-row" style={{ marginTop: "0.3rem" }}>
                    {t.evidence_bases_present.map((b) => (
                      <span key={b} className="chip chip-present">
                        {b}
                      </span>
                    ))}
                  </div>
                )}
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  );
};
