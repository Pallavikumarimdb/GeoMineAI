"""Evaluation metrics for prospectivity models (Phase 5).

Metrics used:
  - ROC-AUC (robust to class imbalance)
  - Capture rate @ top K%: fraction of positives captured in top K% of cells
    (K ∈ {5, 10, 20}) — the primary prospectivity metric
  - Success-rate curve: for each threshold percentile, fraction of positives captured

All metrics are computed on spatial-block held-out test folds only.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score


def capture_at_k(
    y_true: np.ndarray,
    scores: np.ndarray,
    k_pct: float,
) -> float:
    """Fraction of positives captured in the top k% of scored cells.

    Parameters
    ----------
    y_true: binary labels (0/1), length n.
    scores: prospectivity scores, higher = more prospective.
    k_pct: percentage of cells to select (e.g., 5.0 for top 5%).

    Returns
    -------
    Capture rate in [0, 1].  NaN if no positives in y_true.
    """
    n_pos = int(y_true.sum())
    if n_pos == 0:
        return float("nan")
    n_top = max(1, int(np.ceil(len(y_true) * k_pct / 100.0)))
    top_idx = np.argsort(scores)[::-1][:n_top]
    captured = int(y_true[top_idx].sum())
    return captured / n_pos


def success_rate_curve(
    y_true: np.ndarray,
    scores: np.ndarray,
    percentiles: np.ndarray | None = None,
) -> pd.DataFrame:
    """Compute capture rate at every percentile threshold.

    Returns a DataFrame with columns: ``pct_area``, ``capture_rate``.
    """
    if percentiles is None:
        percentiles = np.arange(1, 101, dtype=float)
    rows = []
    for pct in percentiles:
        rows.append({"pct_area": pct, "capture_rate": capture_at_k(y_true, scores, pct)})
    return pd.DataFrame(rows)


def evaluate_fold(
    y_true: np.ndarray,
    scores: np.ndarray,
    fold: int,
    model_name: str,
) -> dict[str, float | int | str]:
    """Compute all metrics for one held-out fold."""
    n_pos = int(y_true.sum())
    n_total = len(y_true)
    result: dict[str, float | int | str] = {
        "fold": fold,
        "model": model_name,
        "n_total": n_total,
        "n_positive": n_pos,
    }
    if n_pos == 0 or n_pos == n_total:
        result["auc"] = float("nan")
        result["capture_5"] = float("nan")
        result["capture_10"] = float("nan")
        result["capture_20"] = float("nan")
        return result

    result["auc"] = float(roc_auc_score(y_true, scores))
    result["capture_5"] = capture_at_k(y_true, scores, 5.0)
    result["capture_10"] = capture_at_k(y_true, scores, 10.0)
    result["capture_20"] = capture_at_k(y_true, scores, 20.0)
    return result


def aggregate_fold_metrics(fold_rows: list[dict]) -> pd.DataFrame:
    """Return mean ± std across folds for each model.

    Folds with no positives are excluded from mean/std.
    """
    df = pd.DataFrame(fold_rows)
    metric_cols = ["auc", "capture_5", "capture_10", "capture_20"]
    summaries = []
    for model, grp in df.groupby("model"):
        row: dict[str, float | str] = {"model": str(model)}
        for col in metric_cols:
            vals = grp[col].dropna()
            row[f"{col}_mean"] = float(vals.mean()) if len(vals) else float("nan")
            row[f"{col}_std"] = float(vals.std()) if len(vals) > 1 else float("nan")
            row[f"{col}_n_folds"] = int(len(vals))
        summaries.append(row)
    return pd.DataFrame(summaries)
