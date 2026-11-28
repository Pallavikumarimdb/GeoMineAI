"""Logistic regression prospectivity model with spatial block CV (Phase 5).

Three ablations are trained and evaluated:
  (a) all_families: all 18 family features
  (b) no_high_risk: exclude S4, S5, T1a, T3 (leakage_risk=high)
  (c) low_risk_only: D3, S1, S6, P3, P4 only (leakage_risk=low)

For each ablation × fold:
  1. Select feature columns for the ablation.
  2. Impute NaN with column *training* median (fitted on train only).
  3. Scale to zero mean / unit variance (fitted on train only).
  4. Fit sklearn LogisticRegression with balanced class weights
     (handles positive-unlabelled imbalance) on training cells.
  5. Score all valid cells (predict_proba[:, 1]).
  6. Collect held-out fold metrics.

A full-data model is also fitted for the final prospectivity map.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from geomine.cache import compute_step_key, is_step_cached, write_step_cache
from geomine.checks import assert_grid_alignment, assert_no_extreme_values
from geomine.config import load_config
from geomine.contracts import LRScoresSchema
from geomine.features.registry import (
    FAMILY_REGISTRY,
    HIGH_RISK_FAMILIES,
    LOW_RISK_FAMILIES,
)
from geomine.validation.metrics import aggregate_fold_metrics, evaluate_fold
from geomine.validation.spatial_cv import get_fold_assignments, spatial_block_cv_splits

# ---------------------------------------------------------------------------
# Feature-set definitions (ablation sets)
# ---------------------------------------------------------------------------


def _ablation_columns(ablation: str, available: list[str]) -> list[str]:
    """Return ordered list of family columns for the given ablation."""
    all_fams = [s.family for s in FAMILY_REGISTRY]
    if ablation == "all_families":
        cols = all_fams
    elif ablation == "no_high_risk":
        cols = [f for f in all_fams if f not in HIGH_RISK_FAMILIES]
    elif ablation == "low_risk_only":
        cols = [f for f in all_fams if f in LOW_RISK_FAMILIES]
    else:
        raise ValueError(f"Unknown ablation: {ablation!r}")
    return [c for c in cols if c in available]


ABLATIONS = ["all_families", "no_high_risk", "low_risk_only"]


# ---------------------------------------------------------------------------
# Pipeline factory
# ---------------------------------------------------------------------------


def _make_pipeline(max_iter: int = 1000, C: float = 1.0) -> Pipeline:
    """Return a sklearn pipeline: median imputer → standard scaler → LR."""
    return Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            (
                "lr",
                LogisticRegression(
                    class_weight="balanced",  # handles PU imbalance
                    max_iter=max_iter,
                    C=C,
                    solver="lbfgs",
                    random_state=42,
                ),
            ),
        ]
    )


# ---------------------------------------------------------------------------
# Step runner
# ---------------------------------------------------------------------------


def run_train(force: bool = False, profile: str | None = None) -> Path:
    """Train logistic regression ablations with spatial CV and score all cells.

    Writes:
      - ``scores_lr.parquet``: per-cell scores for each ablation (full-data model)
      - ``cv_metrics.parquet``: per-fold metrics for all models
      - ``cv_summary.parquet``: mean ± std summary across folds
      - ``fold_assignments.parquet``: cell_id → fold mapping for reproducibility
    """
    cfg = load_config(profile=profile)
    assert cfg.paths.artifacts_dir is not None

    art_dir = cfg.paths.artifacts_dir
    features_path = art_dir / "features.parquet"
    labels_path = art_dir / "labels.parquet"
    grid_path = art_dir / "grid.parquet"
    ga_path = art_dir / "ga_baseline.parquet"

    for p in [features_path, labels_path, grid_path]:
        if not p.exists():
            raise FileNotFoundError(f"Missing {p}. Run earlier pipeline steps first.")

    out_scores = art_dir / "scores_lr.parquet"
    out_metrics = art_dir / "cv_metrics.parquet"
    out_summary = art_dir / "cv_summary.parquet"
    out_folds = art_dir / "fold_assignments.parquet"

    cache_dir = cfg.paths.interim_dir / ".cache"
    step_key = compute_step_key(
        cfg.config_hash(),
        [features_path, labels_path, grid_path],
        extra=f"train:{cfg.grid.active_profile}",
    )
    if is_step_cached(
        cache_dir,
        f"train_{cfg.grid.active_profile}",
        step_key,
        [out_scores, out_metrics, out_summary],
        force,
    ):
        print(f"[train] Cached {out_scores} is up to date.")
        return out_scores

    features_df = pd.read_parquet(features_path)
    labels_df = pd.read_parquet(labels_path)
    grid_df = pd.read_parquet(grid_path)
    available_fams = [s.family for s in FAMILY_REGISTRY if s.family in features_df.columns]

    # Valid study-area sub-frame
    valid_mask = grid_df["in_study_area"].to_numpy()
    valid_grid = grid_df[valid_mask].reset_index(drop=True)
    valid_features = features_df[valid_mask].reset_index(drop=True)
    valid_labels = valid_features[["cell_id"]].merge(
        labels_df[["cell_id", "label"]], on="cell_id", how="left"
    )
    y = valid_labels["label"].fillna(0).astype(int).to_numpy()

    n_pos = int(y.sum())
    n_total = len(y)
    print(
        f"[train] Valid cells: {n_total:,}, positives: {n_pos} (profile={cfg.grid.active_profile})"
    )

    # Fold assignments
    fold_df = get_fold_assignments(grid_df, labels_df, n_folds=5, seed=42)
    fold_map = fold_df.set_index("cell_id")["fold"]
    valid_folds = valid_features["cell_id"].map(fold_map).to_numpy()

    # Print fold stats
    for f in sorted(fold_df["fold"].unique()):
        f_mask = valid_folds == f
        print(f"  Fold {f}: {f_mask.sum():,} cells, {int(y[f_mask].sum())} positives")

    fold_df.to_parquet(out_folds, index=False)

    # -----------------------------------------------------------------------
    # Spatial CV loop
    # -----------------------------------------------------------------------
    all_fold_rows: list[dict[str, Any]] = []

    for ablation in ABLATIONS:
        feat_cols = _ablation_columns(ablation, available_fams)
        X = valid_features[feat_cols].to_numpy(dtype=np.float64)
        print(f"\n[train] Ablation '{ablation}' ({len(feat_cols)} features) ...")

        for fold_idx, (train_idx, test_idx) in enumerate(
            spatial_block_cv_splits(grid_df, labels_df, n_folds=5, seed=42)
        ):
            X_train, X_test = X[train_idx], X[test_idx]
            y_train, y_test = y[train_idx], y[test_idx]

            pipe = _make_pipeline()
            pipe.fit(X_train, y_train)
            scores_test = pipe.predict_proba(X_test)[:, 1]

            fold_row = evaluate_fold(y_test, scores_test, fold_idx, ablation)
            all_fold_rows.append(fold_row)
            n_pos_test = int(y_test.sum())
            auc_str = f"{fold_row['auc']:.3f}" if not np.isnan(fold_row["auc"]) else "N/A"
            print(f"  Fold {fold_idx}: n_test={len(y_test)}, n_pos={n_pos_test}, AUC={auc_str}")

    # -----------------------------------------------------------------------
    # Transparent baseline CV evaluation (if scores_baseline.parquet exists)
    # -----------------------------------------------------------------------
    baseline_path = art_dir / "scores_baseline.parquet"
    if baseline_path.exists():
        bl_df = pd.read_parquet(baseline_path)
        bl_valid = valid_features[["cell_id"]].merge(
            bl_df[["cell_id", "baseline_score"]], on="cell_id", how="left"
        )
        bl_scores = bl_valid["baseline_score"].fillna(0.0).to_numpy()
        for fold_idx, (_, test_idx) in enumerate(
            spatial_block_cv_splits(grid_df, labels_df, n_folds=5, seed=42)
        ):
            all_fold_rows.append(
                evaluate_fold(y[test_idx], bl_scores[test_idx], fold_idx, "baseline")
            )

    # -----------------------------------------------------------------------
    # GA baseline CV evaluation (reprojected scores from ga_baseline.parquet)
    # -----------------------------------------------------------------------
    if ga_path.exists():
        ga_df = pd.read_parquet(ga_path)
        # Match to valid cells
        ga_valid = valid_features[["cell_id"]].merge(ga_df, on="cell_id", how="left")

        for ga_col, model_name in [
            ("IOCG_Final", "ga_comprehensive"),
            ("IOCG_C", "ga_consistent"),
        ]:
            if ga_col not in ga_valid.columns:
                continue
            ga_scores = ga_valid[ga_col].fillna(0.0).to_numpy()

            for fold_idx, (_, test_idx) in enumerate(
                spatial_block_cv_splits(grid_df, labels_df, n_folds=5, seed=42)
            ):
                y_test = y[test_idx]
                scores_test = ga_scores[test_idx]
                fold_row = evaluate_fold(y_test, scores_test, fold_idx, model_name)
                all_fold_rows.append(fold_row)

    # -----------------------------------------------------------------------
    # Fit full-data models and score all valid cells
    # -----------------------------------------------------------------------
    score_cols: dict[str, Any] = {"cell_id": valid_features["cell_id"].to_numpy()}

    for ablation in ABLATIONS:
        feat_cols = _ablation_columns(ablation, available_fams)
        X = valid_features[feat_cols].to_numpy(dtype=np.float64)
        pipe = _make_pipeline()
        pipe.fit(X, y)
        score_cols[f"score_{ablation}"] = pipe.predict_proba(X)[:, 1]
        print(f"[train] Full-data model '{ablation}' fitted.")

    # -----------------------------------------------------------------------
    # Save artifacts
    # -----------------------------------------------------------------------
    scores_df = pd.DataFrame(score_cols)
    assert_grid_alignment(scores_df, valid_grid["cell_id"])
    assert_no_extreme_values(scores_df)
    LRScoresSchema.validate(scores_df)
    art_dir.mkdir(parents=True, exist_ok=True)
    scores_df.to_parquet(out_scores, index=False)

    cv_df = pd.DataFrame(all_fold_rows)
    cv_df.to_parquet(out_metrics, index=False)

    summary_df = aggregate_fold_metrics(all_fold_rows)
    summary_df.to_parquet(out_summary, index=False)

    write_step_cache(cache_dir, f"train_{cfg.grid.active_profile}", step_key)

    print("\n[train] CV Summary:")
    print(summary_df.to_string(index=False))
    print(f"\n[train] Wrote {out_scores}, {out_metrics}, {out_summary}, {out_folds}")
    return out_scores
