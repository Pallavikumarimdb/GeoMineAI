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

export const ExplainPanel: React.FC<ExplainPanelProps> = ({
  data,
  model,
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
    <section className="panel-card" aria-label="Cell explanation" style={{ flex: 1, minHeight: 0 }}>
      {/* Header */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: "0.85rem",
        }}
      >
        <div className="section-head" style={{ marginBottom: 0 }}>
          <div className="icon-badge amber" aria-hidden="true">
            ✦
          </div>
          <div>
            <h2>Cell Explanation</h2>
            <span className="section-sub">Mineral-system breakdown</span>
          </div>
        </div>
        <div role="group" aria-label="Model selector" style={{ display: "flex", gap: "0.3rem" }}>
          <button
            type="button"
            className={`btn ${model === "baseline" ? "btn-primary" : ""}`}
            style={{ fontSize: "0.78rem", padding: "0.36rem 0.7rem" }}
            aria-pressed={model === "baseline"}
            onClick={() => onChangeModel("baseline")}
          >
            Baseline
          </button>
          <button
            type="button"
            className={`btn ${model === "logreg" ? "btn-primary" : ""}`}
            style={{ fontSize: "0.78rem", padding: "0.36rem 0.7rem" }}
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
        <p style={{ color: "var(--text-muted)", margin: 0, fontSize: "0.88rem", lineHeight: 1.5 }}>
          Click anywhere on the study-area map, pick a target, or enter coordinates to inspect a
          cell.
        </p>
      )}

      {!loading && !error && data && (
        <div>
          {/* Score hero */}
          <div className="score-hero">
            <div>
              <div className="score-num">{data.score.toFixed(1)}</div>
              <div
                style={{
                  fontSize: "0.72rem",
                  color: "var(--text-muted)",
                  fontFamily: "var(--font-mono)",
                  marginTop: "0.3rem",
                }}
              >
                {data.cell_id} ({data.cell_lat.toFixed(4)}, {data.cell_lon.toFixed(4)})
              </div>
            </div>
            <div style={{ textAlign: "right" }}>
              <div className="pct-badge">{data.percentile.toFixed(1)}th percentile</div>
              <div
                style={{ fontSize: "0.73rem", color: "var(--text-muted)", marginTop: "0.3rem" }}
              >
                {data.model} ({data.model_role})
              </div>
            </div>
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

          {/* Mineral-System Components */}
          <h3>Mineral-System Components (0–1)</h3>
          {COMP_META.map(({ key, label, color }) => {
            const val = data.components[key];
            return (
              <div className="bar-row" key={key}>
                <span style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>{label}</span>
                <div className="bar-track" aria-hidden="true">
                  <div
                    className="bar-fill"
                    style={{ width: `${Math.min(100, val * 100)}%`, background: color }}
                  />
                </div>
                <span
                  style={{
                    textAlign: "right",
                    fontFamily: "var(--font-mono)",
                    fontSize: "0.82rem",
                    color: color,
                    fontWeight: 700,
                  }}
                >
                  {val.toFixed(2)}
                </span>
              </div>
            );
          })}

          {/* Top Contributor */}
          <h3>Top Contributor &amp; Drivers</h3>
          <div
            style={{
              fontSize: "0.84rem",
              marginBottom: "0.55rem",
              color: "var(--text-secondary)",
              lineHeight: 1.45,
              padding: "0.5rem 0.65rem",
              background: "rgba(34, 211, 238, 0.06)",
              border: "1px solid rgba(34, 211, 238, 0.14)",
              borderRadius: "8px",
            }}
          >
            <strong style={{ color: "var(--accent-bright)" }}>Primary driver: </strong>
            {data.top_contributor.text}
          </div>
          <div>
            {data.top_drivers.map((d) => {
              const pct = Math.min(100, (Math.abs(d.lift) / maxAbsLift) * 100);
              return (
                <div key={d.family} className="driver-pill">
                  <div style={{ color: "var(--text-secondary)", fontSize: "0.82rem" }}>{d.text}</div>
                  <div className="factor-bar-track" aria-hidden="true">
                    <div className="factor-bar-fill pos" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>

          {/* Limiting Factors */}
          {data.limiting_factors.length > 0 && (
            <>
              <h3>Limiting Factors</h3>
              <div>
                {data.limiting_factors.map((d) => {
                  const pct = Math.min(100, (Math.abs(d.lift) / maxAbsLift) * 100);
                  return (
                    <div key={d.family} className="limit-pill">
                      <div style={{ color: "var(--text-secondary)", fontSize: "0.82rem" }}>
                        {d.text}
                      </div>
                      <div className="factor-bar-track" aria-hidden="true">
                        <div className="factor-bar-fill neg" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}

          {/* Data Coverage */}
          <h3>Data Coverage</h3>
          <div
            style={{
              fontSize: "0.82rem",
              fontWeight: 700,
              color:
                data.confidence === "high"
                  ? "var(--pos-bright)"
                  : data.confidence === "low"
                    ? "var(--neg-bright)"
                    : "var(--amber-bright)",
              marginBottom: "0.4rem",
              textTransform: "capitalize",
            }}
          >
            ● {data.confidence} coverage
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

          {/* Nearest Known Deposit */}
          <h3>Nearest Known Deposit (Display Only)</h3>
          <div
            style={{
              fontSize: "0.84rem",
              marginBottom: "0.5rem",
              color: "var(--text-secondary)",
              lineHeight: 1.45,
            }}
          >
            {data.nearest_known_deposit
              ? `${data.nearest_known_deposit.name} — ${data.nearest_known_deposit.distance_km} km, ${data.nearest_known_deposit.type}`
              : "None in dataset"}
          </div>

          {/* GA Map Comparison */}
          <h3>GA Map Comparison (Percentile Space)</h3>
          <table className="validation-table">
            <thead>
              <tr>
                <th>Map</th>
                <th>GA %ile</th>
                <th>Diff (Ours − GA)</th>
                <th>Largest Gap</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(data.comparison).map(([k, v]) => (
                <tr key={k}>
                  <td>{k}</td>
                  <td>{v.percentile.toFixed(1)}%</td>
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

          {/* Caveats */}
          <h3>Caveats</h3>
          <ul
            style={{
              margin: "0.2rem 0 0 1.1rem",
              padding: 0,
              fontSize: "0.8rem",
              color: "var(--text-muted)",
              lineHeight: 1.5,
            }}
          >
            {data.caveats.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
};
