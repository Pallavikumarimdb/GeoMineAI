"""Evaluation metrics for prospectivity models (Phase 5 + Gate 3 fixes).

Metrics used:
  - Tie-aware Capture@K%: fractional counting at the score cut-off (exact
    expected value over random tie-breaks) so tie plateaus never bias results.
  - Pooled spatial-CV AUC and Capture@K%: within each held-out fold, cells are
    ranked by fractional percentile within that fold's area, then pooled across
    folds so deposits are evaluated together with >= 2000-resample deposit
    bootstrap 95% confidence intervals.
  - Per-fold metrics: kept for diagnostics, with folds having < 5 positives
    flagged as ``reliable=False`` ("not reliable").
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
    """Tie-aware fraction of positives captured in the top k% of scored cells.

    Uses fractional counting at the cut-off (exact expectation over uniform
    random tie-breaking):
      1. Cells strictly above the cut-off score are fully included.
      2. Cells tied at the cut-off score contribute proportionally to the
         remaining area budget ``n_top - n_above``.

    Parameters
    ----------
    y_true:
        Binary labels (0/1), length n.
    scores:
        Prospectivity scores, higher = more prospective.
    k_pct:
        Percentage of cells to select in (0, 100].

    Returns
    -------
    Capture rate in [0, 1], or NaN if ``y_true`` has 0 positives.
    """
    y = np.asarray(y_true, dtype=np.int64)
    s = np.asarray(scores, dtype=np.float64)
    n = len(y)
    n_pos = int(y.sum())
    if n == 0 or n_pos == 0:
        return float("nan")
    if k_pct <= 0.0:
        return 0.0
    if k_pct >= 100.0:
        return 1.0

    n_top = (k_pct / 100.0) * n
    # Find the score at rank n_top (descending)
    sorted_desc = np.sort(s)[::-1]
    cutoff_idx = min(n - 1, max(0, int(np.ceil(n_top)) - 1))
    cutoff_score = sorted_desc[cutoff_idx]

    above_mask = s > cutoff_score
    tied_mask = s == cutoff_score

    n_above = int(above_mask.sum())
    n_tied = int(tied_mask.sum())
    pos_above = int(y[above_mask].sum())
    pos_tied = int(y[tied_mask].sum())

    rem = max(0.0, n_top - n_above)
    frac = min(1.0, rem / n_tied) if n_tied > 0 else 0.0
    captured = pos_above + frac * pos_tied
    return float(captured / n_pos)


def score_distribution_stats(scores: np.ndarray) -> dict[str, float | int]:
    """Return tie-plateau diagnostics for a 1-D score array."""
    s = np.asarray(scores, dtype=np.float64)
    s = s[np.isfinite(s)]
    if len(s) == 0:
        return {"n_unique": 0, "largest_tie_plateau": 0, "largest_tie_pct": 0.0}
    _, counts = np.unique(s, return_counts=True)
    max_tie = int(counts.max())
    return {
        "n_unique": int(len(counts)),
        "largest_tie_plateau": max_tie,
        "largest_tie_pct": float(max_tie / len(s) * 100.0),
    }


def fold_percentile_ranks(scores: np.ndarray) -> np.ndarray:
    """Rank scores within a fold into (0, 1] using average-rank for ties."""
    s = pd.Series(np.asarray(scores, dtype=np.float64))
    return (s.rank(method="average", ascending=True) / len(s)).to_numpy(dtype=np.float64)


def bootstrap_pooled_metrics(
    y_pooled: np.ndarray,
    ranks_pooled: np.ndarray,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict[str, float | int]:
    """Compute pooled AUC & Capture@5/10/20% with deposit-resampling 95% CIs.

    Resamples the ``n_pos`` positive deposits with replacement ``n_boot`` times
    while keeping the unlabelled background distribution fixed.
    """
    y = np.asarray(y_pooled, dtype=np.int64)
    r = np.asarray(ranks_pooled, dtype=np.float64)
    pos_mask = y == 1
    pos_ranks = r[pos_mask]
    neg_ranks = np.sort(r[~pos_mask])
    n_pos = len(pos_ranks)
    n_neg = len(neg_ranks)

    if n_pos == 0 or n_neg == 0:
        return {
            "n_deposits": n_pos,
            "auc": float("nan"),
            "auc_ci_low": float("nan"),
            "auc_ci_high": float("nan"),
        }

    # Point estimates
    auc_pt = float(roc_auc_score(y, r))
    cap5_pt = capture_at_k(y, r, 5.0)
    cap10_pt = capture_at_k(y, r, 10.0)
    cap20_pt = capture_at_k(y, r, 20.0)

    # Precompute per-deposit fractional inclusion in top K% against full pooled array
    n_total = len(y)
    sorted_desc = np.sort(r)[::-1]
    dep_in_top: dict[int, np.ndarray] = {}
    for k in (5, 10, 20):
        n_top = (k / 100.0) * n_total
        cutoff = sorted_desc[min(n_total - 1, max(0, int(np.ceil(n_top)) - 1))]
        n_above = int((r > cutoff).sum())
        n_tied = int((r == cutoff).sum())
        frac = min(1.0, max(0.0, n_top - n_above) / n_tied) if n_tied > 0 else 0.0
        w = np.where(pos_ranks > cutoff, 1.0, np.where(pos_ranks == cutoff, frac, 0.0))
        dep_in_top[k] = w

    # Precompute per-deposit Mann-Whitney U contribution vs fixed negative ranks:
    # P(pos > neg) + 0.5 * P(pos == neg)
    idx_left = np.searchsorted(neg_ranks, pos_ranks, side="left")
    idx_right = np.searchsorted(neg_ranks, pos_ranks, side="right")
    dep_auc = (idx_left + 0.5 * (idx_right - idx_left)) / n_neg

    rng = np.random.default_rng(seed)
    boot_idx = rng.integers(0, n_pos, size=(n_boot, n_pos))

    auc_boot = dep_auc[boot_idx].mean(axis=1)
    res: dict[str, float | int] = {
        "n_deposits": n_pos,
        "auc": auc_pt,
        "auc_ci_low": float(np.percentile(auc_boot, 2.5)),
        "auc_ci_high": float(np.percentile(auc_boot, 97.5)),
    }
    for k, pt in ((5, cap5_pt), (10, cap10_pt), (20, cap20_pt)):
        cap_boot = dep_in_top[k][boot_idx].mean(axis=1)
        res[f"capture_{k}"] = pt
        res[f"capture_{k}_ci_low"] = float(np.percentile(cap_boot, 2.5))
        res[f"capture_{k}_ci_high"] = float(np.percentile(cap_boot, 97.5))
    return res


def block_bootstrap_pooled_metrics(
    y_pooled: np.ndarray,
    ranks_pooled: np.ndarray,
    blocks_pooled: np.ndarray,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict[str, float | int]:
    """Cluster-bootstrap 95% CIs by resampling positive blocks with replacement.

    Resamples the ``n_pos_blocks`` spatial blocks that contain >= 1 positive
    deposit (with replacement, ``n_boot`` draws) while keeping the unlabelled
    background rank distribution fixed.  Because deposits within a block are
    spatially clustered, block-level CIs are wider and more honest than
    deposit-level CIs.
    """
    y = np.asarray(y_pooled, dtype=np.int64)
    r = np.asarray(ranks_pooled, dtype=np.float64)
    b = np.asarray(blocks_pooled)
    pos_mask = y == 1
    pos_ranks = r[pos_mask]
    pos_blocks = b[pos_mask]
    neg_ranks = np.sort(r[~pos_mask])
    n_pos = len(pos_ranks)
    n_neg = len(neg_ranks)

    unique_pos_blocks = np.unique(pos_blocks)
    n_pos_blocks = len(unique_pos_blocks)
    if n_pos == 0 or n_neg == 0 or n_pos_blocks == 0:
        return {
            "n_pos_blocks": n_pos_blocks,
            "block_auc_ci_low": float("nan"),
            "block_auc_ci_high": float("nan"),
            "block_capture_5_ci_low": float("nan"),
            "block_capture_5_ci_high": float("nan"),
            "block_capture_10_ci_low": float("nan"),
            "block_capture_10_ci_high": float("nan"),
            "block_capture_20_ci_low": float("nan"),
            "block_capture_20_ci_high": float("nan"),
        }

    # Per-deposit AUC and top-K inclusion vectors
    idx_left = np.searchsorted(neg_ranks, pos_ranks, side="left")
    idx_right = np.searchsorted(neg_ranks, pos_ranks, side="right")
    dep_auc = (idx_left + 0.5 * (idx_right - idx_left)) / n_neg

    n_total = len(y)
    sorted_desc = np.sort(r)[::-1]
    dep_in_top: dict[int, np.ndarray] = {}
    for k in (5, 10, 20):
        n_top = (k / 100.0) * n_total
        cutoff = sorted_desc[min(n_total - 1, max(0, int(np.ceil(n_top)) - 1))]
        n_above = int((r > cutoff).sum())
        n_tied = int((r == cutoff).sum())
        frac = min(1.0, max(0.0, n_top - n_above) / n_tied) if n_tied > 0 else 0.0
        dep_in_top[k] = np.where(pos_ranks > cutoff, 1.0, np.where(pos_ranks == cutoff, frac, 0.0))

    # Group deposit indices by block
    block_dep_indices = [np.where(pos_blocks == blk)[0] for blk in unique_pos_blocks]

    rng = np.random.default_rng(seed)
    auc_boot = np.empty(n_boot, dtype=np.float64)
    cap_boot = {k: np.empty(n_boot, dtype=np.float64) for k in (5, 10, 20)}

    for draw in range(n_boot):
        chosen_blocks = rng.integers(0, n_pos_blocks, size=n_pos_blocks)
        idx = np.concatenate([block_dep_indices[bi] for bi in chosen_blocks])
        auc_boot[draw] = dep_auc[idx].mean()
        for k in (5, 10, 20):
            cap_boot[k][draw] = dep_in_top[k][idx].mean()

    res: dict[str, float | int] = {
        "n_pos_blocks": n_pos_blocks,
        "block_auc_ci_low": float(np.percentile(auc_boot, 2.5)),
        "block_auc_ci_high": float(np.percentile(auc_boot, 97.5)),
    }
    for k in (5, 10, 20):
        res[f"block_capture_{k}_ci_low"] = float(np.percentile(cap_boot[k], 2.5))
        res[f"block_capture_{k}_ci_high"] = float(np.percentile(cap_boot[k], 97.5))
    return res


def success_rate_curve_with_ci(
    y_pooled: np.ndarray,
    ranks_pooled: np.ndarray,
    percentiles: np.ndarray | None = None,
    n_boot: int = 2000,
    seed: int = 42,
) -> pd.DataFrame:
    """Compute pooled success-rate curve (0-100%) with 95% deposit-bootstrap CIs."""
    if percentiles is None:
        percentiles = np.linspace(0.0, 100.0, 101)

    y = np.asarray(y_pooled, dtype=np.int64)
    r = np.asarray(ranks_pooled, dtype=np.float64)
    pos_ranks = r[y == 1]
    n_pos = len(pos_ranks)
    n_total = len(y)
    sorted_desc = np.sort(r)[::-1]

    rng = np.random.default_rng(seed)
    boot_idx = rng.integers(0, n_pos, size=(n_boot, n_pos)) if n_pos > 0 else None

    rows = []
    for pct in percentiles:
        if pct <= 0.0:
            rows.append({"pct_area": 0.0, "capture_rate": 0.0, "ci_low": 0.0, "ci_high": 0.0})
            continue
        if pct >= 100.0:
            rows.append({"pct_area": 100.0, "capture_rate": 1.0, "ci_low": 1.0, "ci_high": 1.0})
            continue
        pt = capture_at_k(y, r, float(pct))
        if boot_idx is not None:
            n_top = (pct / 100.0) * n_total
            cutoff = sorted_desc[min(n_total - 1, max(0, int(np.ceil(n_top)) - 1))]
            n_above = int((r > cutoff).sum())
            n_tied = int((r == cutoff).sum())
            frac = min(1.0, max(0.0, n_top - n_above) / n_tied) if n_tied > 0 else 0.0
            w = np.where(pos_ranks > cutoff, 1.0, np.where(pos_ranks == cutoff, frac, 0.0))
            boot_vals = w[boot_idx].mean(axis=1)
            lo = float(np.percentile(boot_vals, 2.5))
            hi = float(np.percentile(boot_vals, 97.5))
        else:
            lo, hi = float("nan"), float("nan")
        rows.append({"pct_area": float(pct), "capture_rate": pt, "ci_low": lo, "ci_high": hi})
    return pd.DataFrame(rows)


def evaluate_fold(
    y_true: np.ndarray,
    scores: np.ndarray,
    fold: int,
    model_name: str,
    repeat: int = 0,
) -> dict[str, float | int | str | bool]:
    """Compute diagnostics for one held-out fold; mark <5 positives not reliable."""
    n_pos = int(np.sum(y_true))
    n_total = len(y_true)
    reliable = n_pos >= 5
    result: dict[str, float | int | str | bool] = {
        "repeat": repeat,
        "fold": fold,
        "model": model_name,
        "n_total": n_total,
        "n_positive": n_pos,
        "reliable": reliable,
        "reliability_note": "ok" if reliable else "not reliable (<5 positives)",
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
