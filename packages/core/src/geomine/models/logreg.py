"""Logistic regression prospectivity model with spatial block CV (Phase 5 + Gate 3).

Three ablations are trained and evaluated:
  (a) all_families: all 18 family features
  (b) no_high_risk: exclude S4, S5, T1a, T3 (leakage_risk=high)
  (c) low_risk_only: D3, S1, S6, P3, P4 only (leakage_risk=low)

Gate 3 validation design:
  - 3 repeats of 5-fold stratified 100 km spatial block CV (seeds 42, 123, 456).
    Stratifying blocks by positive count uses deposit labels for fold assignment
    only (never for features, scaling, imputation, or model fitting).
  - Within each test fold, cells are ranked by fractional percentile within that
    fold's area, then pooled across folds so deposits are evaluated together with
    2000-resample deposit bootstrap 95% confidence intervals.
  - Per-fold values are saved separately with folds <5 positives marked
    "not reliable".
  - Random-split CV is run strictly as a contrast ("NOT a valid headline metric").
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
from geomine.models.baseline import baseline_ablation_specs, compute_baseline_scores
from geomine.validation.metrics import (
    block_bootstrap_pooled_metrics,
    bootstrap_pooled_metrics,
    evaluate_fold,
    fold_percentile_ranks,
    score_distribution_stats,
)
from geomine.validation.plots import plot_success_rate_curves
from geomine.validation.spatial_cv import (
    buffered_spatial_block_cv_splits,
    cross_block_deposit_pairs,
    get_fold_assignments,
    lodo_splits,
    random_cv_splits,
    spatial_block_cv_splits,
)

ABLATIONS = ["all_families", "no_high_risk", "low_risk_only"]
REPEAT_SEEDS = [42, 123, 456]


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


def _make_pipeline(max_iter: int = 1000, C: float = 1.0) -> Pipeline:
    """Return a sklearn pipeline: median imputer -> standard scaler -> LR."""
    return Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            (
                "lr",
                LogisticRegression(
                    class_weight="balanced",
                    max_iter=max_iter,
                    C=C,
                    solver="lbfgs",
                    random_state=42,
                ),
            ),
        ]
    )


def run_train(force: bool = False, profile: str | None = None) -> Path:
    """Train logistic regression ablations with 3-repeat spatial CV and score all cells."""
    cfg = load_config(profile=profile)
    assert cfg.paths.artifacts_dir is not None

    art_dir = cfg.paths.artifacts_dir
    features_path = art_dir / "features.parquet"
    labels_path = art_dir / "labels.parquet"
    grid_path = art_dir / "grid.parquet"
    ga_path = art_dir / "ga_baseline.parquet"
    baseline_path = art_dir / "scores_baseline.parquet"

    for p in [features_path, labels_path, grid_path]:
        if not p.exists():
            raise FileNotFoundError(f"Missing {p}. Run earlier pipeline steps first.")

    out_scores = art_dir / "scores_lr.parquet"
    out_metrics = art_dir / "cv_metrics.parquet"
    out_pooled = art_dir / "cv_pooled.parquet"
    out_summary = art_dir / "cv_summary.parquet"
    out_folds = art_dir / "fold_assignments.parquet"
    out_random = art_dir / "cv_random_contrast.parquet"
    out_dist = art_dir / "score_distribution.parquet"
    out_buffered = art_dir / "cv_buffered.parquet"
    out_lodo = art_dir / "cv_lodo.parquet"
    out_per_district = art_dir / "cv_per_district.parquet"
    out_pairs = art_dir / "cross_block_pairs.parquet"
    out_buf_folds = art_dir / "cv_buffered_folds.parquet"
    out_bl_abl = art_dir / "cv_baseline_ablations.parquet"
    out_bl_lodo = art_dir / "cv_baseline_lodo.parquet"

    cache_dir = cfg.paths.interim_dir / ".cache"
    step_key = compute_step_key(
        cfg.config_hash(),
        [features_path, labels_path, grid_path],
        extra=f"train_v4:{cfg.grid.active_profile}",
    )
    if is_step_cached(
        cache_dir,
        f"train_{cfg.grid.active_profile}",
        step_key,
        [
            out_scores,
            out_metrics,
            out_pooled,
            out_summary,
            out_random,
            out_dist,
            out_buffered,
            out_lodo,
            out_per_district,
            out_pairs,
            out_folds,
            out_buf_folds,
            out_bl_abl,
            out_bl_lodo,
        ],
        force,
    ):
        print(f"[train] Cached {out_scores} is up to date.")
        return out_scores

    features_df = pd.read_parquet(features_path)
    labels_df = pd.read_parquet(labels_path)
    grid_df = pd.read_parquet(grid_path)
    available_fams = [s.family for s in FAMILY_REGISTRY if s.family in features_df.columns]

    valid_mask = grid_df["in_study_area"].to_numpy()
    valid_grid = grid_df[valid_mask].reset_index(drop=True)
    valid_features = features_df[valid_mask].reset_index(drop=True)
    valid_labels = valid_features[["cell_id"]].merge(
        labels_df[["cell_id", "label"]], on="cell_id", how="left"
    )
    y = valid_labels["label"].fillna(0).astype(int).to_numpy()

    print(
        f"[train] Valid cells: {len(y):,}, positives: {int(y.sum())} "
        f"(profile={cfg.grid.active_profile}, repeats={len(REPEAT_SEEDS)})"
    )

    # Save repeat 0 fold assignments & cross-block <=20 km pairs
    fold_df = get_fold_assignments(grid_df, labels_df, n_folds=5, seed=REPEAT_SEEDS[0])
    fold_df.to_parquet(out_folds, index=False)
    pairs = cross_block_deposit_pairs(grid_df, labels_df, fold_df, max_dist_m=20000.0)
    pd.DataFrame(pairs).to_parquet(out_pairs, index=False)

    valid_blocks = valid_grid["block_id"].to_numpy()
    valid_lons = valid_grid["lon"].to_numpy()

    # Static comparison score arrays on valid cells
    static_models: dict[str, np.ndarray] = {}
    if baseline_path.exists():
        bl_df = pd.read_parquet(baseline_path)
        bl_valid = valid_features[["cell_id"]].merge(
            bl_df[["cell_id", "baseline_score"]], on="cell_id", how="left"
        )
        static_models["baseline"] = bl_valid["baseline_score"].fillna(0.0).to_numpy()

    if ga_path.exists():
        ga_df = pd.read_parquet(ga_path)
        ga_valid = valid_features[["cell_id"]].merge(ga_df, on="cell_id", how="left")
        if "IOCG_Final" in ga_valid.columns:
            static_models["ga_comprehensive"] = ga_valid["IOCG_Final"].fillna(0.0).to_numpy()
        if "IOCG_C" in ga_valid.columns:
            static_models["ga_consistent"] = ga_valid["IOCG_C"].fillna(0.0).to_numpy()

    # -----------------------------------------------------------------------
    # 3-repeat spatial block CV loop (pooled within-fold ranks + per-fold)
    # -----------------------------------------------------------------------
    all_fold_rows: list[dict[str, Any]] = []
    pooled_rows: list[dict[str, Any]] = []
    repeat0_pooled: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    repeat0_meta: dict[str, tuple[np.ndarray, np.ndarray]] = {}  # (blocks, lons)

    for rep_idx, seed in enumerate(REPEAT_SEEDS):
        splits = list(spatial_block_cv_splits(grid_df, labels_df, n_folds=5, seed=seed))

        # 1) LR ablations
        for ablation in ABLATIONS:
            feat_cols = _ablation_columns(ablation, available_fams)
            X = valid_features[feat_cols].to_numpy(dtype=np.float64)
            pooled_y_parts: list[np.ndarray] = []
            pooled_rank_parts: list[np.ndarray] = []
            pooled_blk_parts: list[np.ndarray] = []
            pooled_lon_parts: list[np.ndarray] = []

            for fold_idx, (train_idx, test_idx) in enumerate(splits):
                pipe = _make_pipeline()
                pipe.fit(X[train_idx], y[train_idx])
                scores_test = pipe.predict_proba(X[test_idx])[:, 1]

                all_fold_rows.append(
                    evaluate_fold(y[test_idx], scores_test, fold_idx, ablation, repeat=rep_idx)
                )
                pooled_y_parts.append(y[test_idx])
                pooled_rank_parts.append(fold_percentile_ranks(scores_test))
                pooled_blk_parts.append(valid_blocks[test_idx])
                pooled_lon_parts.append(valid_lons[test_idx])

            y_pool = np.concatenate(pooled_y_parts)
            r_pool = np.concatenate(pooled_rank_parts)
            b_pool = np.concatenate(pooled_blk_parts)
            l_pool = np.concatenate(pooled_lon_parts)
            if rep_idx == 0:
                repeat0_pooled[ablation] = (y_pool, r_pool)
                repeat0_meta[ablation] = (b_pool, l_pool)
            boot = bootstrap_pooled_metrics(y_pool, r_pool, n_boot=2000, seed=seed)
            b_boot = block_bootstrap_pooled_metrics(y_pool, r_pool, b_pool, n_boot=2000, seed=seed)
            pooled_rows.append(
                {"repeat": rep_idx, "seed": seed, "model": ablation, **boot, **b_boot}
            )

        # 2) Baseline + GA maps evaluated on identical folds
        for model_name, sc_arr in static_models.items():
            pooled_y_parts = []
            pooled_rank_parts = []
            pooled_blk_parts = []
            pooled_lon_parts = []
            for fold_idx, (_, test_idx) in enumerate(splits):
                scores_test = sc_arr[test_idx]
                all_fold_rows.append(
                    evaluate_fold(y[test_idx], scores_test, fold_idx, model_name, repeat=rep_idx)
                )
                pooled_y_parts.append(y[test_idx])
                pooled_rank_parts.append(fold_percentile_ranks(scores_test))
                pooled_blk_parts.append(valid_blocks[test_idx])
                pooled_lon_parts.append(valid_lons[test_idx])

            y_pool = np.concatenate(pooled_y_parts)
            r_pool = np.concatenate(pooled_rank_parts)
            b_pool = np.concatenate(pooled_blk_parts)
            l_pool = np.concatenate(pooled_lon_parts)
            if rep_idx == 0:
                repeat0_pooled[model_name] = (y_pool, r_pool)
                repeat0_meta[model_name] = (b_pool, l_pool)
            boot = bootstrap_pooled_metrics(y_pool, r_pool, n_boot=2000, seed=seed)
            b_boot = block_bootstrap_pooled_metrics(y_pool, r_pool, b_pool, n_boot=2000, seed=seed)
            pooled_rows.append(
                {"repeat": rep_idx, "seed": seed, "model": model_name, **boot, **b_boot}
            )

    # -----------------------------------------------------------------------
    # 50 km Buffered Spatial Block CV (repeat 0) + per-fold diagnostics
    # -----------------------------------------------------------------------
    unbuf_rep0 = list(spatial_block_cv_splits(grid_df, labels_df, n_folds=5, seed=REPEAT_SEEDS[0]))
    buf_splits = list(
        buffered_spatial_block_cv_splits(
            grid_df, labels_df, buffer_m=50000.0, n_folds=5, seed=REPEAT_SEEDS[0]
        )
    )
    buf_fold_diag: list[dict[str, Any]] = []
    for f_idx, ((tr_u, te_u), (tr_b, _)) in enumerate(zip(unbuf_rep0, buf_splits, strict=False)):
        te_pos_blks = sorted(set(valid_blocks[te_u][y[te_u] == 1]))
        tr_pos_after = int(y[tr_b].sum())
        buf_fold_diag.append(
            {
                "fold": f_idx,
                "test_pos_blocks": ", ".join(te_pos_blks),
                "n_test_pos": int(y[te_u].sum()),
                "train_pos_before": int(y[tr_u].sum()),
                "train_pos_after": tr_pos_after,
                "skipped": tr_pos_after == 0,
            }
        )
    pd.DataFrame(buf_fold_diag).to_parquet(out_buf_folds, index=False)

    buf_rows: list[dict[str, Any]] = []
    for ablation in ABLATIONS:
        feat_cols = _ablation_columns(ablation, available_fams)
        X = valid_features[feat_cols].to_numpy(dtype=np.float64)
        py, pr, pb = [], [], []
        n_skipped = 0
        for train_idx, test_idx in buf_splits:
            if int(y[train_idx].sum()) == 0:
                n_skipped += 1
                continue
            pipe = _make_pipeline()
            pipe.fit(X[train_idx], y[train_idx])
            py.append(y[test_idx])
            pr.append(fold_percentile_ranks(pipe.predict_proba(X[test_idx])[:, 1]))
            pb.append(valid_blocks[test_idx])
        if not py:
            boot = bootstrap_pooled_metrics(np.array([], dtype=np.int64), np.array([]))
            b_boot = block_bootstrap_pooled_metrics(
                np.array([], dtype=np.int64), np.array([]), np.array([])
            )
        else:
            y_p, r_p, b_p = np.concatenate(py), np.concatenate(pr), np.concatenate(pb)
            boot = bootstrap_pooled_metrics(y_p, r_p, n_boot=2000, seed=42)
            b_boot = block_bootstrap_pooled_metrics(y_p, r_p, b_p, n_boot=2000, seed=42)
        buf_rows.append({"model": ablation, "n_skipped_folds": n_skipped, **boot, **b_boot})

    for model_name, sc_arr in static_models.items():
        py, pr, pb = [], [], []
        n_skipped = 0
        for train_idx, test_idx in buf_splits:
            if int(y[train_idx].sum()) == 0:
                n_skipped += 1
                continue
            py.append(y[test_idx])
            pr.append(fold_percentile_ranks(sc_arr[test_idx]))
            pb.append(valid_blocks[test_idx])
        if not py:
            boot = bootstrap_pooled_metrics(np.array([], dtype=np.int64), np.array([]))
            b_boot = block_bootstrap_pooled_metrics(
                np.array([], dtype=np.int64), np.array([]), np.array([])
            )
        else:
            y_p, r_p, b_p = np.concatenate(py), np.concatenate(pr), np.concatenate(pb)
            boot = bootstrap_pooled_metrics(y_p, r_p, n_boot=2000, seed=42)
            b_boot = block_bootstrap_pooled_metrics(y_p, r_p, b_p, n_boot=2000, seed=42)
        buf_rows.append({"model": model_name, "n_skipped_folds": n_skipped, **boot, **b_boot})
    pd.DataFrame(buf_rows).to_parquet(out_buffered, index=False)

    # -----------------------------------------------------------------------
    # Leave-One-District-Out (LODO: lon < 137)
    # -----------------------------------------------------------------------
    lodo_rows: list[dict[str, Any]] = []
    for split_name, train_idx, test_idx in lodo_splits(grid_df, lon_split=137.0):
        for ablation in ABLATIONS:
            feat_cols = _ablation_columns(ablation, available_fams)
            X = valid_features[feat_cols].to_numpy(dtype=np.float64)
            pipe = _make_pipeline()
            pipe.fit(X[train_idx], y[train_idx])
            sc_test = pipe.predict_proba(X[test_idx])[:, 1]
            r_test = fold_percentile_ranks(sc_test)
            boot = bootstrap_pooled_metrics(y[test_idx], r_test, n_boot=2000, seed=42)
            b_boot = block_bootstrap_pooled_metrics(
                y[test_idx], r_test, valid_blocks[test_idx], n_boot=2000, seed=42
            )
            lodo_rows.append({"transfer": split_name, "model": ablation, **boot, **b_boot})
        for model_name, sc_arr in static_models.items():
            r_test = fold_percentile_ranks(sc_arr[test_idx])
            boot = bootstrap_pooled_metrics(y[test_idx], r_test, n_boot=2000, seed=42)
            b_boot = block_bootstrap_pooled_metrics(
                y[test_idx], r_test, valid_blocks[test_idx], n_boot=2000, seed=42
            )
            lodo_rows.append({"transfer": split_name, "model": model_name, **boot, **b_boot})
    pd.DataFrame(lodo_rows).to_parquet(out_lodo, index=False)

    # -----------------------------------------------------------------------
    # Per-district metrics (from Repeat 0 pooled held-out ranks)
    # -----------------------------------------------------------------------
    dist_perf_rows: list[dict[str, Any]] = []
    for model_name, (y_p, r_p) in repeat0_pooled.items():
        b_p, l_p = repeat0_meta[model_name]
        for d_name, d_mask in [
            ("Tennant Creek", l_p < 137.0),
            ("Cloncurry-Mount Isa", l_p >= 137.0),
        ]:
            boot = bootstrap_pooled_metrics(y_p[d_mask], r_p[d_mask], n_boot=2000, seed=42)
            b_boot = block_bootstrap_pooled_metrics(
                y_p[d_mask], r_p[d_mask], b_p[d_mask], n_boot=2000, seed=42
            )
            dist_perf_rows.append({"district": d_name, "model": model_name, **boot, **b_boot})
    pd.DataFrame(dist_perf_rows).to_parquet(out_per_district, index=False)

    # -----------------------------------------------------------------------
    # Baseline ablations (no fitting on deposits)
    # -----------------------------------------------------------------------
    bl_weights = {k: v for k, v in cfg.baseline_weights.weights.items()}
    bl_eps = cfg.baseline_weights.eps
    rep0_splits = list(spatial_block_cv_splits(grid_df, labels_df, n_folds=5, seed=REPEAT_SEEDS[0]))

    bl_abl_rows: list[dict[str, Any]] = []
    bl_lodo_rows: list[dict[str, Any]] = []
    for bl_name, comp_map, w_map in baseline_ablation_specs(bl_weights):
        bl_sc = compute_baseline_scores(valid_features, comp_map, w_map, eps=bl_eps).to_numpy()
        py = [y[te] for _, te in rep0_splits]
        pr = [fold_percentile_ranks(bl_sc[te]) for _, te in rep0_splits]
        pb = [valid_blocks[te] for _, te in rep0_splits]
        y_p, r_p, b_p = np.concatenate(py), np.concatenate(pr), np.concatenate(pb)
        boot = bootstrap_pooled_metrics(y_p, r_p, n_boot=2000, seed=42)
        b_boot = block_bootstrap_pooled_metrics(y_p, r_p, b_p, n_boot=2000, seed=42)
        bl_abl_rows.append({"model": bl_name, **boot, **b_boot})

        if bl_name in ("baseline_all_18", "baseline_no_high_risk"):
            for split_name, _, te in lodo_splits(grid_df, lon_split=137.0):
                r_te = fold_percentile_ranks(bl_sc[te])
                l_boot = bootstrap_pooled_metrics(y[te], r_te, n_boot=2000, seed=42)
                lb_boot = block_bootstrap_pooled_metrics(
                    y[te], r_te, valid_blocks[te], n_boot=2000, seed=42
                )
                bl_lodo_rows.append({"transfer": split_name, "model": bl_name, **l_boot, **lb_boot})

    pd.DataFrame(bl_abl_rows).to_parquet(out_bl_abl, index=False)
    pd.DataFrame(bl_lodo_rows).to_parquet(out_bl_lodo, index=False)

    # -----------------------------------------------------------------------
    # Random-split CV contrast (NOT a valid headline metric)
    # -----------------------------------------------------------------------
    random_rows: list[dict[str, Any]] = []
    rand_splits = list(random_cv_splits(y, n_folds=5, seed=42))
    for ablation in ["no_high_risk", "all_families"]:
        feat_cols = _ablation_columns(ablation, available_fams)
        X = valid_features[feat_cols].to_numpy(dtype=np.float64)
        pooled_y_parts = []
        pooled_rank_parts = []
        for _fold_idx, (train_idx, test_idx) in enumerate(rand_splits):
            pipe = _make_pipeline()
            pipe.fit(X[train_idx], y[train_idx])
            scores_test = pipe.predict_proba(X[test_idx])[:, 1]
            pooled_y_parts.append(y[test_idx])
            pooled_rank_parts.append(fold_percentile_ranks(scores_test))
        y_pool = np.concatenate(pooled_y_parts)
        r_pool = np.concatenate(pooled_rank_parts)
        boot = bootstrap_pooled_metrics(y_pool, r_pool, n_boot=2000, seed=42)
        random_rows.append(
            {
                "cv_type": "random_split_NOT_VALID_HEADLINE",
                "model": ablation,
                **boot,
            }
        )

    # -----------------------------------------------------------------------
    # Fit full-data models + score distribution diagnostics
    # -----------------------------------------------------------------------
    score_cols: dict[str, Any] = {"cell_id": valid_features["cell_id"].to_numpy()}
    dist_rows: list[dict[str, Any]] = []

    for ablation in ABLATIONS:
        feat_cols = _ablation_columns(ablation, available_fams)
        X = valid_features[feat_cols].to_numpy(dtype=np.float64)
        pipe = _make_pipeline()
        pipe.fit(X, y)
        sc = pipe.predict_proba(X)[:, 1]
        score_cols[f"score_{ablation}"] = sc
        dist_rows.append({"model": ablation, **score_distribution_stats(sc)})

    for model_name, sc_arr in static_models.items():
        dist_rows.append({"model": model_name, **score_distribution_stats(sc_arr)})

    # -----------------------------------------------------------------------
    # Save artifacts & plots
    # -----------------------------------------------------------------------
    scores_df = pd.DataFrame(score_cols)
    assert_grid_alignment(scores_df, valid_grid["cell_id"])
    assert_no_extreme_values(scores_df)
    LRScoresSchema.validate(scores_df)

    art_dir.mkdir(parents=True, exist_ok=True)
    scores_df.to_parquet(out_scores, index=False)
    pd.DataFrame(all_fold_rows).to_parquet(out_metrics, index=False)

    pooled_df = pd.DataFrame(pooled_rows)
    pooled_df.to_parquet(out_pooled, index=False)

    # Headline summary: repeat 0 pooled point estimates + 95% CIs + repeat range
    rep0 = pooled_df[pooled_df["repeat"] == 0].copy()
    rep_stats = (
        pooled_df.groupby("model")
        .agg(
            auc_repeat_min=("auc", "min"),
            auc_repeat_max=("auc", "max"),
            cap10_repeat_min=("capture_10", "min"),
            cap10_repeat_max=("capture_10", "max"),
        )
        .reset_index()
    )
    summary_df = rep0.merge(rep_stats, on="model").sort_values("auc", ascending=False)
    summary_df.to_parquet(out_summary, index=False)

    pd.DataFrame(random_rows).to_parquet(out_random, index=False)
    pd.DataFrame(dist_rows).to_parquet(out_dist, index=False)

    # Plot success-rate curves
    plot_paths = [art_dir / "success_rate_curves.png"]
    if cfg.paths.docs_dir is not None:
        plot_paths.append(
            cfg.paths.docs_dir / "figures" / f"success_rate_curves_{cfg.grid.active_profile}.png"
        )
        if cfg.grid.active_profile == "final":
            plot_paths.append(cfg.paths.docs_dir / "figures" / "success_rate_curves.png")
    plot_success_rate_curves(
        repeat0_pooled,
        plot_paths,
        title=(
            f"Pooled Spatial Block CV Success-Rate Curves "
            f"({cfg.grid.active_profile}, {cfg.grid.cell_size_m} m, n={int(y.sum())} deposits)"
        ),
    )

    write_step_cache(cache_dir, f"train_{cfg.grid.active_profile}", step_key)

    print("\n[train] Pooled Spatial CV Summary (repeat 0 + 95% deposit-bootstrap CI):")
    cols_show = [
        "model",
        "n_deposits",
        "auc",
        "auc_ci_low",
        "auc_ci_high",
        "capture_5",
        "capture_10",
        "capture_20",
    ]
    print(summary_df[cols_show].to_string(index=False))
    return out_scores
