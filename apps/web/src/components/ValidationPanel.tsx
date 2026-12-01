import React, { useEffect } from "react";
import type { MetaResponse } from "../api/client";
import { ErrorState } from "./ErrorState";

interface ValidationPanelProps {
  open: boolean;
  onClose: () => void;
  meta: MetaResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

interface ValModelRow {
  model: string;
  transfer?: string;
  auc: number;
  auc_block_ci: number[];
  capture_10: number;
  capture_10_block_ci: number[];
}

export const ValidationPanel: React.FC<ValidationPanelProps> = ({
  open,
  onClose,
  meta,
  loading,
  error,
  onRetry,
}) => {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const formatCi = (ci: unknown, scale = 1, digits = 3, suffix = ""): string => {
    if (!Array.isArray(ci) || ci.length < 2) return "—";
    return `${(Number(ci[0]) * scale).toFixed(digits)}${suffix}, ${(Number(ci[1]) * scale).toFixed(digits)}${suffix}`;
  };

  const val = meta?.validation as Record<string, unknown> | undefined;
  const headline = val?.headline as Record<string, unknown> | undefined;
  const pooled = val?.pooled as
    | { n_deposits: number; n_blocks: number; models: ValModelRow[] }
    | undefined;
  const buffered = val?.buffered_50km as
    | { n_deposits: number; n_blocks: number; models: ValModelRow[] }
    | undefined;
  const lodo = val?.lodo as { indicative_note: string; transfers: ValModelRow[] } | undefined;

  return (
    <div
      className="drawer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Validation Report"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="drawer-panel">
        <div className="drawer-head">
          <div>
            <h2>Model Validation &amp; Limitations</h2>
            <p className="drawer-sub">How much confidence the evidence supports</p>
          </div>
          <button type="button" className="btn" onClick={onClose} aria-label="Close validation report">
            Close
          </button>
        </div>

        <div className="warn-box" style={{ marginTop: "0.85rem" }}>
          Scores are a relative ranking, not a probability of finding a deposit.
        </div>

        {loading && <div className="skeleton" aria-label="Loading validation metadata" />}
        {!loading && error && <ErrorState message={error} onRetry={onRetry} />}

        {!loading && !error && meta && (
          <>
            {headline && (
              <div className="panel-card" style={{ marginBottom: "0.85rem" }}>
                <div className="metric-grid">
                  <div className="metric-tile">
                    <div className="metric-value">{Number(headline.auc).toFixed(3)}</div>
                    <div className="metric-label">AUC</div>
                  </div>
                  <div className="metric-tile">
                    <div className="metric-value">
                      {(Number(headline.capture_10) * 100).toFixed(1)}%
                    </div>
                    <div className="metric-label">Capture @10%</div>
                  </div>
                  <div className="metric-tile">
                    <div className="metric-value">{String(headline.n_deposits)}</div>
                    <div className="metric-label">Deposits</div>
                  </div>
                  <div className="metric-tile">
                    <div className="metric-value">{String(headline.n_blocks)}</div>
                    <div className="metric-label">Spatial blocks</div>
                  </div>
                </div>
                <p style={{ margin: "0.75rem 0 0", fontSize: "0.76rem", color: "var(--text-secondary)" }}>
                  <strong style={{ color: "var(--text)" }}>{String(headline.primary_model)}</strong>{" "}
                  · {String(headline.scheme)} · AUC block CI:{" "}
                  {Array.isArray(headline.auc_block_ci)
                    ? headline.auc_block_ci.map((x) => Number(x).toFixed(3)).join(" – ")
                    : "—"}
                </p>
                <p style={{ margin: "0.3rem 0 0", fontSize: "0.73rem", color: "var(--text-muted)" }}>
                  {String(headline.caveat)}
                </p>
              </div>
            )}

            {pooled && (
              <>
                <h3>
                  Pooled spatial block CV (n={pooled.n_deposits} deposits, {pooled.n_blocks} blocks)
                </h3>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Model</th>
                      <th>AUC [Block 95% CI]</th>
                      <th>Cap@10% [Block 95% CI]</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pooled.models.map((r) => (
                      <tr key={r.model}>
                        <td>{r.model}</td>
                        <td>
                          {r.auc.toFixed(3)} [{formatCi(r.auc_block_ci)}]
                        </td>
                        <td>
                          {(r.capture_10 * 100).toFixed(1)}% [{formatCi(r.capture_10_block_ci, 100, 1, "%")}]
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}

            {buffered && (
              <>
                <h3>
                  50 km buffered spatial CV (n={buffered.n_deposits} deposits, {buffered.n_blocks}{" "}
                  blocks)
                </h3>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Model</th>
                      <th>AUC [Block 95% CI]</th>
                      <th>Cap@10%</th>
                    </tr>
                  </thead>
                  <tbody>
                    {buffered.models.map((r) => (
                      <tr key={r.model}>
                        <td>{r.model}</td>
                        <td>
                          {r.auc.toFixed(3)} [{formatCi(r.auc_block_ci)}]
                        </td>
                        <td>{(r.capture_10 * 100).toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}

            {lodo && (
              <>
                <h3>Leave-one-district-out ({lodo.indicative_note})</h3>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Transfer</th>
                      <th>Model</th>
                      <th>AUC [Block 95% CI]</th>
                      <th>Cap@10%</th>
                    </tr>
                  </thead>
                  <tbody>
                    {lodo.transfers.map((r, i) => (
                      <tr key={`${r.transfer}-${r.model}-${i}`}>
                        <td>{r.transfer}</td>
                        <td>{r.model}</td>
                        <td>
                          {r.auc.toFixed(3)} [{formatCi(r.auc_block_ci)}]
                        </td>
                        <td>{(r.capture_10 * 100).toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}

            <h3>Limitations</h3>
            <ul>
              {meta.limitations.map((lim) => (
                <li key={lim} style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                  {lim}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </div>
  );
};
