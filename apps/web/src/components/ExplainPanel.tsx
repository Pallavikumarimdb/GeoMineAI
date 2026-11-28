import React from "react";
import type { ExplainResponse } from "../api/client";
import { ErrorState } from "./ErrorState";

interface ExplainPanelProps {
  data: ExplainResponse | null;
  model: "baseline" | "logreg";
  onChangeModel: (m: "baseline" | "logreg") => void;
  loading: boolean;
  error: { message: string; hint?: string } | null;
  onRetry?: () => void;
}

const COMP_LABELS: Array<[keyof ExplainResponse["components"], string]> = [
  ["source", "Source"],
  ["energy", "Energy"],
  ["pathway", "Pathway"],
  ["deposition", "Deposition"],
];

export const ExplainPanel: React.FC<ExplainPanelProps> = ({
  data,
  model,
  onChangeModel,
  loading,
  error,
  onRetry,
}) => {
  return (
    <section className="panel-card" aria-label="Cell explanation">
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: "0.5rem",
        }}
      >
        <h2 style={{ margin: 0 }}>Cell Explanation</h2>
        <div role="group" aria-label="Model selector" style={{ display: "flex", gap: "0.25rem" }}>
          <button
            type="button"
            className={`btn ${model === "baseline" ? "btn-primary" : ""}`}
            aria-pressed={model === "baseline"}
            onClick={() => onChangeModel("baseline")}
          >
            Baseline
          </button>
          <button
            type="button"
            className={`btn ${model === "logreg" ? "btn-primary" : ""}`}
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
        <p style={{ color: "var(--text-muted)", margin: 0 }}>
          Click anywhere on the study-area map, pick a target, or enter coordinates to inspect a
          cell.
        </p>
      )}

      {!loading && !error && data && (
        <div>
          <div className="score-hero">
            <div>
              <div className="score-num">{data.score.toFixed(1)}</div>
              <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                Cell {data.cell_id} ({data.cell_lat.toFixed(4)}, {data.cell_lon.toFixed(4)})
              </div>
            </div>
            <div style={{ textAlign: "right" }}>
              <div style={{ fontWeight: 700 }}>{data.percentile.toFixed(1)}th percentile</div>
              <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                {data.model} ({data.model_role})
              </div>
            </div>
          </div>

          {data.confidence === "low" && (
            <div className="warn-box" role="status">
              Low data coverage: only {data.coverage.evidence_bases_present.length}/3 evidence bases
              are active here ({data.coverage.evidence_bases_silent.join(", ")} silent).
            </div>
          )}

          <h3>Mineral-System Components (0–1)</h3>
          {COMP_LABELS.map(([key, label]) => {
            const val = data.components[key];
            return (
              <div className="bar-row" key={key}>
                <span>{label}</span>
                <div className="bar-track" aria-hidden="true">
                  <div className="bar-fill" style={{ width: `${Math.min(100, val * 100)}%` }} />
                </div>
                <span style={{ textAlign: "right", fontFamily: "var(--font-mono)" }}>
                  {val.toFixed(2)}
                </span>
              </div>
            );
          })}

          <h3>Top Contributor & Drivers</h3>
          <div style={{ fontSize: "0.82rem", marginBottom: "0.35rem" }}>
            <strong>Primary driver:</strong> {data.top_contributor.text}
          </div>
          <ul style={{ margin: "0.2rem 0 0.5rem 1.1rem", padding: 0, fontSize: "0.8rem" }}>
            {data.top_drivers.map((d) => (
              <li key={d.family}>{d.text}</li>
            ))}
          </ul>

          {data.limiting_factors.length > 0 && (
            <>
              <h3>Limiting Factors</h3>
              <ul style={{ margin: "0.2rem 0 0.5rem 1.1rem", padding: 0, fontSize: "0.8rem" }}>
                {data.limiting_factors.map((d) => (
                  <li key={d.family}>{d.text}</li>
                ))}
              </ul>
            </>
          )}

          <h3>Data Coverage</h3>
          <div style={{ fontSize: "0.8rem", fontWeight: 600 }}>
            data coverage: {data.confidence}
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

          <h3>Nearest Known Deposit (Display Only)</h3>
          <div style={{ fontSize: "0.8rem", marginBottom: "0.45rem" }}>
            {data.nearest_known_deposit
              ? `${data.nearest_known_deposit.name} (${data.nearest_known_deposit.distance_km} km, ${data.nearest_known_deposit.type})`
              : "None in dataset"}
          </div>

          <h3>GA Map Comparison (Percentile Space)</h3>
          <table className="data-table">
            <thead>
              <tr>
                <th>Map</th>
                <th>GA %ile</th>
                <th>Diff (Ours − GA)</th>
                <th>Largest Component Gap</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(data.comparison).map(([k, v]) => (
                <tr key={k}>
                  <td>{k}</td>
                  <td>{v.percentile.toFixed(1)}%</td>
                  <td>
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
          <ul style={{ margin: "0.2rem 0 0 1.1rem", padding: 0, fontSize: "0.78rem" }}>
            {data.caveats.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
};
