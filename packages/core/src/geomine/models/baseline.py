"""Transparent weighted-geometric-mean baseline model (Phase 4).

Formula (per valid cell):
  component_k = mean(family_scores_in_component_k)
  score = 100 * exp(sum_k(w_k * ln(max(eps, component_k))))

where:
  - family score = coverage fraction in [0, 1]
  - eps = floor applied before log to prevent log(0)  (config: eps=0.05)
  - w_k = component weight from baseline_weights.yaml (default 0.25 each)

This replicates GA's approach of averaging families within a component
before combining components, ensuring no component is dominated by one
criterion.  Weights are set by geological reasoning, never tuned on deposits.

The consistent GA map (IOCG_C) shares D3 and S6 as direct inputs (corr≈1.0),
so the comparison tests *combination strategy* not independent data.
Documented in docs/decisions.md.
"""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from geomine.cache import compute_step_key, is_step_cached, write_step_cache
from geomine.checks import assert_grid_alignment, assert_no_extreme_values
from geomine.config import load_config
from geomine.contracts import BaselineScoresSchema
from geomine.features.registry import COMPONENT_FAMILIES, HIGH_RISK_FAMILIES


def baseline_ablation_specs(
    weights: dict[str, float],
) -> list[tuple[str, dict[str, list[str]], dict[str, float]]]:
    """Return (name, component_families, weights) for Gate 3b baseline ablations:
    (a) all 18 families, (b) without 4 high-risk families, (c) drop-one-component.
    """
    specs: list[tuple[str, dict[str, list[str]], dict[str, float]]] = [
        ("baseline_all_18", COMPONENT_FAMILIES, weights),
        (
            "baseline_no_high_risk",
            {
                comp: [f for f in fams if f not in HIGH_RISK_FAMILIES]
                for comp, fams in COMPONENT_FAMILIES.items()
            },
            weights,
        ),
    ]
    for drop_comp in COMPONENT_FAMILIES:
        kept_comps = {c: fams for c, fams in COMPONENT_FAMILIES.items() if c != drop_comp}
        w_val = 1.0 / len(kept_comps)
        kept_weights = {c: w_val for c in kept_comps}
        specs.append((f"baseline_drop_{drop_comp}", kept_comps, kept_weights))
    return specs


# ---------------------------------------------------------------------------
# Core scoring function
# ---------------------------------------------------------------------------


def compute_baseline_scores(
    features_df: pd.DataFrame,
    component_families: dict[str, list[str]],
    weights: dict[str, float],
    eps: float = 0.05,
) -> pd.Series:
    """Compute weighted geometric mean baseline score for every cell.

    Parameters
    ----------
    features_df:
        Must have ``cell_id`` column plus one column per family.
        NaN = outside study area; treated as missing (score→NaN).
    component_families:
        Mapping from component name → list of family column names.
    weights:
        Mapping from component name → weight (must sum to 1.0).
    eps:
        Floor applied to component scores before taking ln.
        Prevents log(0) for components with zero coverage.
        Justified: a cell with zero in every family for one component is
        genuinely unfavourable, not missing; eps keeps it low but finite.

    Returns
    -------
    pd.Series of float, indexed like features_df, NaN outside study area.
    """
    n = len(features_df)
    log_sum = np.zeros(n, dtype=np.float64)
    all_valid = np.ones(n, dtype=bool)

    for comp, fam_list in component_families.items():
        present = [f for f in fam_list if f in features_df.columns]
        if not present:
            raise ValueError(f"Component '{comp}': no family columns found.")
        comp_scores = features_df[present].to_numpy(dtype=np.float64)  # (n, k)
        # Mark cells where all families in this component are NaN → outside study
        any_valid = ~np.all(np.isnan(comp_scores), axis=1)
        all_valid &= any_valid
        # Component score = mean of non-NaN families; NaN rows get 0 (floored by eps)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            comp_mean = np.nanmean(comp_scores, axis=1)
        comp_mean = np.where(np.isnan(comp_mean), 0.0, comp_mean)
        floored = np.maximum(comp_mean, eps)
        log_sum += weights[comp] * np.log(floored)

    raw_score = 100.0 * np.exp(log_sum)
    # Mask cells outside study area
    result = np.where(all_valid, raw_score, np.nan)
    return pd.Series(result, index=features_df.index, name="baseline_score")


def decompose_contributions(
    features_df: pd.DataFrame,
    component_families: dict[str, list[str]],
    weights: dict[str, float],
    eps: float = 0.05,
) -> pd.DataFrame:
    """Return per-component log-contributions for valid cells.

    Useful for the logit-decomposition unit test: contributions must sum
    to 1.0 (as fractions of total log score) within 1e-9 tolerance.

    Returns a DataFrame with columns: cell_id, <comp1>, <comp2>, ... where
    each component column holds w_k * ln(max(eps, mean(families_in_comp))).
    """
    rows: list[dict[str, Any]] = []
    for _, row in features_df.iterrows():
        total_log = 0.0
        comp_logs: dict[str, float] = {}
        for comp, fam_list in component_families.items():
            present = [f for f in fam_list if f in features_df.columns]
            vals = [row[f] for f in present if pd.notna(row[f])]
            mean_val = float(np.mean(vals)) if vals else 0.0
            log_contrib = weights[comp] * np.log(max(eps, mean_val))
            comp_logs[comp] = log_contrib
            total_log += log_contrib
        entry: dict[str, Any] = {"cell_id": row["cell_id"]}
        entry.update(comp_logs)
        entry["total_log"] = total_log
        rows.append(entry)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Step runner
# ---------------------------------------------------------------------------


def run_baseline(force: bool = False, profile: str | None = None) -> Path:
    """Score every valid cell with the transparent geometric-mean baseline.

    Writes ``scores_baseline.parquet`` with columns:
      cell_id, baseline_score, source_<comp>, energy_<comp>, ...
    (one column per component contribution).
    """
    cfg = load_config(profile=profile)
    assert cfg.paths.artifacts_dir is not None

    art_dir = cfg.paths.artifacts_dir
    features_path = art_dir / "features.parquet"
    if not features_path.exists():
        raise FileNotFoundError(f"Missing {features_path}. Run `geomine features` first.")

    out_path = art_dir / "scores_baseline.parquet"
    cache_dir = cfg.paths.interim_dir / ".cache"
    step_key = compute_step_key(
        cfg.config_hash(),
        [features_path],
        extra=f"baseline:{cfg.grid.active_profile}",
    )
    if is_step_cached(
        cache_dir, f"baseline_{cfg.grid.active_profile}", step_key, [out_path], force
    ):
        print(f"[baseline] Cached {out_path} is up to date.")
        return out_path

    features_df = pd.read_parquet(features_path)
    weights = {k: v for k, v in cfg.baseline_weights.weights.items()}
    eps = cfg.baseline_weights.eps

    print(f"[baseline] Scoring {len(features_df):,} cells (eps={eps}, weights={weights}) ...")
    scores = compute_baseline_scores(features_df, COMPONENT_FAMILIES, weights, eps=eps)

    # Build output with per-component contributions
    out_rows: dict[str, Any] = {
        "cell_id": features_df["cell_id"].to_numpy(),
        "baseline_score": scores.to_numpy(),
    }
    for comp, fam_list in COMPONENT_FAMILIES.items():
        present = [f for f in fam_list if f in features_df.columns]
        comp_arr = features_df[present].to_numpy(dtype=np.float64)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            comp_mean = np.nanmean(comp_arr, axis=1)
        comp_mean = np.where(np.isnan(comp_mean), 0.0, comp_mean)
        out_rows[f"comp_{comp}"] = np.maximum(comp_mean, eps)

    out_df = pd.DataFrame(out_rows)
    assert_grid_alignment(out_df, features_df["cell_id"])
    assert_no_extreme_values(out_df)
    BaselineScoresSchema.validate(out_df)

    art_dir.mkdir(parents=True, exist_ok=True)
    out_df.to_parquet(out_path, index=False)
    write_step_cache(cache_dir, f"baseline_{cfg.grid.active_profile}", step_key)

    valid_scores = scores.dropna()
    print(
        f"[baseline] Wrote {out_path}: "
        f"{len(valid_scores):,} scored cells, "
        f"score range [{valid_scores.min():.2f}, {valid_scores.max():.2f}]"
    )
    return out_path
