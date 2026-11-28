import React, { useRef, useState } from "react";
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
  const [nInput, setNInput] = useState(n);
  const [kmInput, setKmInput] = useState(minKm);
  const btnRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const handleApply = (e: React.FormEvent) => {
    e.preventDefault();
    onChangeParams(Math.min(20, Math.max(1, nInput)), Math.min(200, Math.max(0, kmInput)));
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

      <form onSubmit={handleApply} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.45rem" }}>
        <div className="field-row">
          <label htmlFor="targets-n">Count (1–20)</label>
          <input
            id="targets-n"
            type="number"
            min={1}
            max={20}
            value={nInput}
            onChange={(e) => setNInput(Number(e.target.value))}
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
            onChange={(e) => setKmInput(Number(e.target.value))}
          />
        </div>
        <button type="submit" className="btn btn-amber" style={{ gridColumn: "1 / -1", marginBottom: "0.6rem" }}>
          Update Targets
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
          <div style={{ fontSize: "0.73rem", color: "var(--text-muted)", marginBottom: "0.45rem" }}>
            Districts represented: {data.districts_represented.join(", ")}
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
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontWeight: 700 }}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: "0.45rem" }}>
                    <span className="rank-badge">#{t.rank}</span>
                    <span>{t.district}</span>
                  </span>
                  <span style={{ fontFamily: "var(--font-mono)", fontSize: "0.76rem", color: "var(--amber-bright)" }}>
                    {t.score.toFixed(1)} ({t.percentile.toFixed(1)}%)
                  </span>
                </div>
                <div style={{ fontSize: "0.76rem", marginTop: "0.3rem", color: "var(--text-secondary)" }}>
                  {t.reason}
                </div>
                <div style={{ fontSize: "0.71rem", color: "var(--text-muted)", marginTop: "0.2rem" }}>
                  Nearest deposit:{" "}
                  {t.nearest_known_deposit
                    ? `${t.nearest_known_deposit.name} (${t.nearest_known_deposit.distance_km} km)`
                    : "N/A"}{" "}
                  &middot; coverage: {t.confidence}
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  );
};
