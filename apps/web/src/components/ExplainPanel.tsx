import React from "react";
import type { ExplainResponse } from "../api/client";
import { ErrorState } from "./ErrorState";

interface ExplainPanelProps {
  data: ExplainResponse | null;
  model: "baseline" | "logreg";
  activeLayerName?: string;
  onChangeModel: (m: "baseline" | "logreg") => void;
  loading: boolean;
  error: { message: string; hint?: string } | null;
  onRetry?: () => void;
}

const COMP_META: Array<{
  key: keyof ExplainResponse["components"];
  label: string;
  color: string;
}> = [
  { key: "source", label: "Source", color: "#22d3ee" },
  { key: "energy", label: "Energy", color: "#f59e0b" },
  { key: "pathway", label: "Pathway", color: "#a78bfa" },
  { key: "deposition", label: "Deposition", color: "#34d399" },
];

const CONFIDENCE_COLOR: Record<ExplainResponse["confidence"], string> = {
  high: "var(--pos-bright)",
  medium: "var(--amber-bright)",
  low: "var(--neg-bright)",
};

/** Remove the trailing "(+0.458)" / "(below typical, -0.327)" suffix — the
 *  value is already shown in its own column, so keeping it in the sentence
 *  just makes the list noisy. */
const cleanSignalText = (text: string) =>
  text.replace(/\s*\([^()]*[+-]\d+(?:\.\d+)?\)\s*$/, "").trim();

const formatPercentile = (value: number) => `Percentile ${value.toFixed(1)}`;

export const ExplainPanel: React.FC<ExplainPanelProps> = ({
  data,
  model,
  activeLayerName,
  onChangeModel,
  loading,
  error,
  onRetry,
}) => {
  const maxAbsLift = data
    ? Math.max(
        0.05,
        ...data.top_drivers.map((d) => Math.abs(d.lift)),
        ...data.limiting_factors.map((d) => Math.abs(d.lift))
      )
    : 1;

  return (
    <section className="panel-card explain-panel" aria-label="Cell explanation">
      <div className="panel-title-row">
        <div className="section-head">
          <div className="icon-badge amber" aria-hidden="true">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="8" />
              <path d="M12 2v4M12 18v4M2 12h4M18 12h4" />
            </svg>
          </div>
          <div>
            <h2>Cell Explanation</h2>
            <span className="section-sub">
              {activeLayerName && activeLayerName !== model
                ? `Explain: ${model} · Map: ${activeLayerName}`
                : "Mineral-system breakdown"}
            </span>
          </div>
        </div>
        <div className="segmented" role="group" aria-label="Model selector">
          <button
            type="button"
            className="segmented-btn"
            aria-pressed={model === "baseline"}
            onClick={() => onChangeModel("baseline")}
          >
            Baseline
          </button>
          <button
            type="button"
            className="segmented-btn"
            aria-pressed={model === "logreg"}
            onClick={() => onChangeModel("logreg")}
          >
            LogReg
          </button>
        </div>
      </div>

      {loading && (
        <div aria-label="Loading explanation">
          <div className="skeleton" />
          <div className="skeleton" style={{ width: "80%" }} />
          <div className="skeleton" style={{ width: "60%" }} />
        </div>
      )}

      {!loading && error && (
        <ErrorState message={error.message} hint={error.hint} onRetry={onRetry} />
      )}

      {!loading && !error && !data && (
        <div className="empty-state">
          <div className="empty-state-icon" aria-hidden="true">
            ⌖
          </div>
          <div className="empty-state-title">No cell selected</div>
          <p>Click anywhere on the map, pick a target, or enter coordinates to inspect a cell.</p>
        </div>
      )}

      {!loading && !error && data && (
        <div>
          <div className="score-hero">
            <div>
              <div className="score-num">{data.score.toFixed(1)}</div>
              <span className="score-label">Prospectivity score</span>
            </div>
            <div className="score-side">
              <div className="pct-badge">{formatPercentile(data.percentile)}</div>
              <div className="score-meta">
                {data.model} · {data.model_role}
              </div>
            </div>
          </div>

          <div className="cell-meta">
            {data.cell_id} · {data.cell_lat.toFixed(4)}, {data.cell_lon.toFixed(4)}
          </div>

          {data.model === "logreg" && (
            <div className="warn-box" role="note">
              LogReg is an uncalibrated model index trained on positive-unlabelled data, NOT a
              probability.
            </div>
          )}

          {data.confidence === "low" && (
            <div className="warn-box" role="status">
              Low data coverage: only {data.coverage.evidence_bases_present.length}/3 evidence bases
              are active here ({data.coverage.evidence_bases_silent.join(", ")} silent).
            </div>
          )}

          <div className="section-label">
            <span>Mineral-system components</span>
            <span className="section-label-hint">0–1 scale</span>
          </div>
          <div className="component-list">
            {COMP_META.map(({ key, label, color }) => {
              const val = data.components[key];
              return (
                <div className="bar-row" key={key}>
                  <span className="bar-label">{label}</span>
                  <div className="bar-track" aria-hidden="true">
                    <div
                      className="bar-fill"
                      style={{ width: `${Math.min(100, val * 100)}%`, background: color }}
                    />
                  </div>
                  <span className="bar-value" style={{ color }}>
                    {val.toFixed(2)}
                  </span>
                </div>
              );
            })}
          </div>

          <div className="section-label">
            <span>Why this score</span>
          </div>
          <div className="callout">
            <strong>Primary driver: </strong>
            {cleanSignalText(data.top_contributor.text)}
          </div>
          <div className="signal-list">
            {data.top_drivers
              .filter((d) => d.family !== data.top_contributor.family)
              .map((d) => {
                const pct = Math.min(100, (Math.abs(d.lift) / maxAbsLift) * 100);
                return (
                  <div key={d.family} className="signal-row">
                    <span className="signal-icon pos" aria-hidden="true">
                      ↑
                    </span>
                    <div className="signal-body">
                      <div className="signal-text">{cleanSignalText(d.text)}</div>
                      <div className="factor-bar-track" aria-hidden="true">
                        <div className="factor-bar-fill pos" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                    <span className="signal-value pos">
                      {d.lift >= 0 ? "+" : ""}
                      {d.lift.toFixed(3)}
                    </span>
                  </div>
                );
              })}
          </div>

          {data.limiting_factors.length > 0 && (
            <>
              <div className="section-label">
                <span>Limiting factors</span>
              </div>
              <div className="signal-list">
                {data.limiting_factors.map((d) => {
                  const pct = Math.min(100, (Math.abs(d.lift) / maxAbsLift) * 100);
                  return (
                    <div key={d.family} className="signal-row">
                      <span className="signal-icon neg" aria-hidden="true">
                        ↓
                      </span>
                      <div className="signal-body">
                        <div className="signal-text">{cleanSignalText(d.text)}</div>
                        <div className="factor-bar-track" aria-hidden="true">
                          <div className="factor-bar-fill neg" style={{ width: `${pct}%` }} />
                        </div>
                      </div>
                      <span className="signal-value neg">{d.lift.toFixed(3)}</span>
                    </div>
                  );
                })}
              </div>
            </>
          )}

          <div className="section-label">
            <span>Data coverage</span>
          </div>
          <div
            className="coverage-status"
            style={{ color: CONFIDENCE_COLOR[data.confidence] }}
          >
            <span className="coverage-dot" aria-hidden="true" />
            {data.confidence} coverage
          </div>
          <div className="chip-row">
            {data.coverage.evidence_bases_present.map((b) => (
              <span key={b} className="chip chip-present">
                Present: {b}
              </span>
            ))}
            {data.coverage.evidence_bases_silent.map((b) => (
              <span key={b} className="chip chip-silent">
                Silent: {b}
              </span>
            ))}
          </div>
          {data.coverage.notes && (
            <div style={{ fontSize: "0.7rem", color: "var(--text-muted)", lineHeight: 1.45 }}>
              {data.coverage.notes}
            </div>
          )}

          <details className="details-card">
            <summary>
              Reference details
              <span className="summary-hint">Deposit · GA comparison · caveats</span>
            </summary>
            <div className="details-body">
              <h3>Nearest known deposit (display only)</h3>
              <div className="detail-kv">
                <span>Deposit</span>
                <span>
                  {data.nearest_known_deposit
                    ? `${data.nearest_known_deposit.name} · ${data.nearest_known_deposit.distance_km} km`
                    : "None in dataset"}
                </span>
              </div>
              {data.nearest_known_deposit && (
                <div className="detail-kv">
                  <span>Type</span>
                  <span>{data.nearest_known_deposit.type}</span>
                </div>
              )}

              <h3>GA map comparison (percentile space)</h3>
              <table className="validation-table">
                <thead>
                  <tr>
                    <th>Map</th>
                    <th>GA Rank</th>
                    <th>Diff</th>
                    <th>Largest gap</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(data.comparison).map(([k, v]) => (
                    <tr key={k}>
                      <td>{k}</td>
                      <td>{formatPercentile(v.percentile)}</td>
                      <td
                        style={{
                          color:
                            Math.abs(v.percentile_diff) > 15
                              ? "var(--neg-bright)"
                              : "var(--text-secondary)",
                          fontWeight: Math.abs(v.percentile_diff) > 15 ? 700 : undefined,
                        }}
                      >
                        {v.percentile_diff >= 0 ? "+" : ""}
                        {v.percentile_diff.toFixed(1)} pp
                      </td>
                      <td>
                        {String(v.largest_component_gap.component)} (
                        {Number(v.largest_component_gap.gap_points).toFixed(1)} pp)
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <h3>Caveats</h3>
              <ul
                style={{
                  margin: "0.2rem 0 0 1.1rem",
                  padding: 0,
                  fontSize: "0.76rem",
                  color: "var(--text-muted)",
                  lineHeight: 1.5,
                }}
              >
                {data.caveats.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </div>
          </details>
        </div>
      )}
    </section>
  );
};
