"""Model explanation and run-metadata utilities (Phase 6 + Gate 3 per-cell explanations).

Writes:
  - ``lr_coefficients.parquet``: standardized LR weights & odds ratios per ablation
  - ``explain_baseline.parquet``: per-cell baseline score, percentile, 4 component
    scores, log-contributions (summing to ln(score/100)), top-3 drivers, coverage
    flag + confidence, and post-hoc GA comparison scores.
  - ``explain_logreg.parquet``: per-cell LR score, logit, intercept, percentile,
    4 component scores, per-family contributions (summing + intercept to logit),
    top-3 drivers, coverage flag + confidence, and post-hoc GA comparison scores.
  - ``meta.json``: machine-readable run summary for the future FastAPI server.
"""

from __future__ import annotations

import json
import warnings
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from geomine.config import GeoMineConfig, load_config
from geomine.features.registry import (
    COMPONENT_FAMILIES,
    FAMILY_BY_NAME,
    FAMILY_LABELS,
    FAMILY_REGISTRY,
)
from geomine.models.baseline import compute_baseline_scores
from geomine.models.logreg import ABLATIONS, _ablation_columns, _make_pipeline


def _confidence_from_coverage(cov_row: pd.Series) -> str:
    n_bases = (
        int(cov_row["has_geology"]) + int(cov_row["has_geophysics"]) + int(cov_row["has_crustal"])
    )
    if n_bases >= 3:
        return "high"
    if n_bases == 2:
        return "medium"
    return "low"


def _load_ga_posthoc(art_dir: Path, cell_ids: pd.Series) -> pd.DataFrame:
    """Load GA baseline scores strictly for post-hoc comparison columns."""
    ga_path = art_dir / "ga_baseline.parquet"
    out = pd.DataFrame({"cell_id": cell_ids})
    if not ga_path.exists():
        out["ga_comprehensive_score"] = np.nan
        out["ga_consistent_score"] = np.nan
        return out
    ga = pd.read_parquet(ga_path)
    cols = {"cell_id": ga["cell_id"]}
    cols["ga_comprehensive_score"] = ga["IOCG_Final"] if "IOCG_Final" in ga.columns else np.nan
    cols["ga_consistent_score"] = ga["IOCG_C"] if "IOCG_C" in ga.columns else np.nan
    return out.merge(pd.DataFrame(cols), on="cell_id", how="left")


def compute_lr_coefficients(
    features_df: pd.DataFrame,
    labels_df: pd.DataFrame,
    grid_df: pd.DataFrame,
) -> pd.DataFrame:
    """Fit full-data LR pipelines and return standardized coefficients per family."""
    valid_mask = grid_df["in_study_area"].to_numpy()
    valid_features = features_df[valid_mask].reset_index(drop=True)
    valid_labels = valid_features[["cell_id"]].merge(
        labels_df[["cell_id", "label"]], on="cell_id", how="left"
    )
    y = valid_labels["label"].fillna(0).astype(int).to_numpy()
    available_fams = [s.family for s in FAMILY_REGISTRY if s.family in features_df.columns]

    rows: list[dict[str, Any]] = []
    for ablation in ABLATIONS:
        cols = _ablation_columns(ablation, available_fams)
        X = valid_features[cols].to_numpy(dtype=np.float64)
        pipe = _make_pipeline()
        pipe.fit(X, y)
        lr = pipe.named_steps["lr"]
        coefs = lr.coef_[0]
        intercept = float(lr.intercept_[0])
        for fam, coef in zip(cols, coefs, strict=False):
            spec = FAMILY_BY_NAME[fam]
            rows.append(
                {
                    "ablation": ablation,
                    "family": fam,
                    "component": spec.component,
                    "leakage_risk": spec.leakage_risk,
                    "coef": float(coef),
                    "odds_ratio": float(np.exp(coef)),
                    "intercept": intercept,
                }
            )
    return pd.DataFrame(rows)


def compute_lr_district_coefficients(
    features_df: pd.DataFrame,
    labels_df: pd.DataFrame,
    grid_df: pd.DataFrame,
    ablation: str = "no_high_risk",
    lon_split: float = 137.0,
) -> pd.DataFrame:
    """Compare standardized LR coefficients fitted on TC only, Cloncurry-MtIsa only, and all."""
    valid_mask = grid_df["in_study_area"].to_numpy()
    vg = grid_df[valid_mask].reset_index(drop=True)
    vf = features_df[valid_mask].reset_index(drop=True)
    vl = vf[["cell_id"]].merge(labels_df[["cell_id", "label"]], on="cell_id", how="left")
    y = vl["label"].fillna(0).astype(int).to_numpy()

    available_fams = [s.family for s in FAMILY_REGISTRY if s.family in vf.columns]
    cols = _ablation_columns(ablation, available_fams)
    X = vf[cols].to_numpy(dtype=np.float64)

    tc_mask = (vg["lon"] < lon_split).to_numpy()
    mi_mask = ~tc_mask

    coefs_by_scope: dict[str, np.ndarray] = {}
    for scope, mask in [
        ("tc", tc_mask),
        ("mt_isa", mi_mask),
        ("all", np.ones(len(vg), dtype=bool)),
    ]:
        pipe = _make_pipeline()
        pipe.fit(X[mask], y[mask])
        coefs_by_scope[scope] = pipe.named_steps["lr"].coef_[0]

    rows: list[dict[str, Any]] = []
    for j, fam in enumerate(cols):
        c_tc = float(coefs_by_scope["tc"][j])
        c_mi = float(coefs_by_scope["mt_isa"][j])
        c_all = float(coefs_by_scope["all"][j])
        spec = FAMILY_BY_NAME[fam]
        rows.append(
            {
                "family": fam,
                "component": spec.component,
                "coef_tc": c_tc,
                "coef_mt_isa": c_mi,
                "coef_all": c_all,
                "sign_flip_tc_vs_mt_isa": bool((c_tc * c_mi) < 0),
            }
        )
    return pd.DataFrame(rows)


def build_explain_baseline(
    cfg: GeoMineConfig,
    features_df: pd.DataFrame,
    coverage_df: pd.DataFrame,
    grid_df: pd.DataFrame,
    ga_posthoc_df: pd.DataFrame,
) -> pd.DataFrame:
    """Build per-cell explanations for the transparent geometric-mean baseline.

    Guarantee: sum(ln_contrib_<comp>) == ln(score / 100.0) within 1e-9.
    """
    valid_mask = grid_df["in_study_area"].to_numpy()
    vf = features_df[valid_mask].reset_index(drop=True)
    vc = vf[["cell_id"]].merge(coverage_df, on="cell_id", how="left")
    vga = vf[["cell_id"]].merge(ga_posthoc_df, on="cell_id", how="left")

    weights = {k: v for k, v in cfg.baseline_weights.weights.items()}
    eps = cfg.baseline_weights.eps

    scores = compute_baseline_scores(vf, COMPONENT_FAMILIES, weights, eps=eps).to_numpy()
    percentiles = pd.Series(scores).rank(method="average", pct=True).to_numpy() * 100.0

    out: dict[str, Any] = {
        "cell_id": vf["cell_id"].to_numpy(),
        "score": scores,
        "percentile": percentiles,
    }

    comp_ln_contribs: dict[str, np.ndarray] = {}
    for comp, fam_list in COMPONENT_FAMILIES.items():
        present = [f for f in fam_list if f in vf.columns]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            comp_mean = np.nanmean(vf[present].to_numpy(dtype=np.float64), axis=1)
        comp_mean = np.where(np.isnan(comp_mean), 0.0, comp_mean)
        floored = np.maximum(comp_mean, eps)
        out[f"comp_{comp}"] = floored
        ln_c = weights[comp] * np.log(floored)
        out[f"ln_contrib_{comp}"] = ln_c
        comp_ln_contribs[comp] = ln_c

    # Per-family raw values & exact proportional allocation of component log-contribution
    all_fams = [s.family for s in FAMILY_REGISTRY if s.family in vf.columns]
    fam_alloc: dict[str, np.ndarray] = {}
    for comp, fam_list in COMPONENT_FAMILIES.items():
        present = [f for f in fam_list if f in vf.columns]
        raw_mat = vf[present].fillna(0.0).to_numpy(dtype=np.float64)
        row_sum = raw_mat.sum(axis=1, keepdims=True)
        shares = np.where(
            row_sum > 0, raw_mat / np.where(row_sum > 0, row_sum, 1.0), 1.0 / len(present)
        )
        alloc_mat = shares * comp_ln_contribs[comp][:, None]
        for j, fam in enumerate(present):
            out[f"fam_{fam}"] = vf[fam].to_numpy(dtype=np.float64)
            out[f"contrib_{fam}"] = alloc_mat[:, j]
            fam_alloc[fam] = alloc_mat[:, j]

    # Lift = contrib - median(contrib) across valid study-area cells
    contrib_mat = np.column_stack([fam_alloc[f] for f in all_fams])
    med_contrib = np.median(contrib_mat, axis=0, keepdims=True)
    lift_mat = contrib_mat - med_contrib
    for j, fam in enumerate(all_fams):
        out[f"lift_{fam}"] = lift_mat[:, j]

    top3_list: list[str] = []
    limit3_list: list[str] = []
    for i in range(len(vf)):
        row_lift = lift_mat[i]
        pos_idx = [j for j in np.argsort(row_lift)[::-1] if row_lift[j] > 1e-6][:3]
        neg_idx = [j for j in np.argsort(row_lift) if row_lift[j] < -1e-6][:3]
        drivers = [
            f"{all_fams[j]} ({FAMILY_LABELS.get(all_fams[j], all_fams[j])}, {row_lift[j]:+.3f})"
            for j in pos_idx
        ]
        limits = [
            f"{all_fams[j]} ({FAMILY_LABELS.get(all_fams[j], all_fams[j])}, {row_lift[j]:+.3f})"
            for j in neg_idx
        ]
        top3_list.append("; ".join(drivers) if drivers else "No above-median drivers")
        limit3_list.append("; ".join(limits) if limits else "No below-median limiting factors")

    out["top_3_drivers"] = top3_list
    out["limiting_factors"] = limit3_list
    out["coverage_flag"] = vc["coverage_flag"].to_numpy()
    out["confidence"] = [_confidence_from_coverage(vc.iloc[i]) for i in range(len(vc))]
    out["ga_comprehensive_score"] = vga["ga_comprehensive_score"].to_numpy()
    out["ga_consistent_score"] = vga["ga_consistent_score"].to_numpy()
    return pd.DataFrame(out)


def build_explain_logreg(
    features_df: pd.DataFrame,
    labels_df: pd.DataFrame,
    coverage_df: pd.DataFrame,
    grid_df: pd.DataFrame,
    ga_posthoc_df: pd.DataFrame,
    ablation: str = "no_high_risk",
) -> pd.DataFrame:
    """Build per-cell additive logit explanations for logistic regression.

    Guarantee: sum(contrib_<family>) + intercept == logit and sigmoid(logit) == score
    within 1e-9.
    """
    valid_mask = grid_df["in_study_area"].to_numpy()
    vf = features_df[valid_mask].reset_index(drop=True)
    vc = vf[["cell_id"]].merge(coverage_df, on="cell_id", how="left")
    vga = vf[["cell_id"]].merge(ga_posthoc_df, on="cell_id", how="left")
    vl = vf[["cell_id"]].merge(labels_df[["cell_id", "label"]], on="cell_id", how="left")
    y = vl["label"].fillna(0).astype(int).to_numpy()

    available_fams = [s.family for s in FAMILY_REGISTRY if s.family in vf.columns]
    cols = _ablation_columns(ablation, available_fams)
    X = vf[cols].to_numpy(dtype=np.float64)

    pipe = _make_pipeline()
    pipe.fit(X, y)

    X_imp = pipe.named_steps["imputer"].transform(X)
    X_std = pipe.named_steps["scaler"].transform(X_imp)
    lr = pipe.named_steps["lr"]
    coefs = lr.coef_[0]
    intercept = float(lr.intercept_[0])

    # Additive logit contributions per family
    contribs = X_std * coefs[None, :]  # (n_cells, n_features)
    logits = contribs.sum(axis=1) + intercept
    scores = 1.0 / (1.0 + np.exp(-logits))
    percentiles = pd.Series(scores).rank(method="average", pct=True).to_numpy() * 100.0

    out: dict[str, Any] = {
        "cell_id": vf["cell_id"].to_numpy(),
        "ablation": np.full(len(vf), ablation),
        "score": scores,
        "logit": logits,
        "intercept": np.full(len(vf), intercept),
        "percentile": percentiles,
    }

    # 4 component scores (raw mean of component families for consistent API shape)
    for comp, fam_list in COMPONENT_FAMILIES.items():
        present = [f for f in fam_list if f in vf.columns]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            comp_mean = np.nanmean(vf[present].to_numpy(dtype=np.float64), axis=1)
        out[f"comp_{comp}"] = np.where(np.isnan(comp_mean), 0.0, comp_mean)

    for j, fam in enumerate(cols):
        out[f"contrib_{fam}"] = contribs[:, j]

    # Lift = contrib - median(contrib) across valid study-area cells
    med_c = np.median(contribs, axis=0, keepdims=True)
    lift_mat = contribs - med_c
    for j, fam in enumerate(cols):
        out[f"lift_{fam}"] = lift_mat[:, j]

    top3_list: list[str] = []
    limit3_list: list[str] = []
    for i in range(len(vf)):
        row_lift = lift_mat[i]
        pos_idx = [j for j in np.argsort(row_lift)[::-1] if row_lift[j] > 1e-6][:3]
        neg_idx = [j for j in np.argsort(row_lift) if row_lift[j] < -1e-6][:3]
        drivers = [
            f"{cols[j]} ({FAMILY_LABELS.get(cols[j], cols[j])}, {row_lift[j]:+.3f})"
            for j in pos_idx
        ]
        limits = [
            f"{cols[j]} ({FAMILY_LABELS.get(cols[j], cols[j])}, {row_lift[j]:+.3f})"
            for j in neg_idx
        ]
        top3_list.append("; ".join(drivers) if drivers else "No above-median logit drivers")
        limit3_list.append("; ".join(limits) if limits else "No below-median limiting factors")

    out["top_3_drivers"] = top3_list
    out["limiting_factors"] = limit3_list
    out["coverage_flag"] = vc["coverage_flag"].to_numpy()
    out["confidence"] = [_confidence_from_coverage(vc.iloc[i]) for i in range(len(vc))]
    out["ga_comprehensive_score"] = vga["ga_comprehensive_score"].to_numpy()
    out["ga_consistent_score"] = vga["ga_consistent_score"].to_numpy()
    return pd.DataFrame(out)


def _format_val_rows(df: pd.DataFrame) -> list[dict[str, Any]]:
    rows = []
    for _, r in df.iterrows():
        entry: dict[str, Any] = {
            "model": str(r["model"]),
            "auc": float(r["auc"]),
            "auc_deposit_ci": [float(r["auc_ci_low"]), float(r["auc_ci_high"])],
            "auc_block_ci": [float(r["block_auc_ci_low"]), float(r["block_auc_ci_high"])],
        }
        if "transfer" in r:
            entry["transfer"] = str(r["transfer"])
        for k in (5, 10, 20):
            entry[f"capture_{k}"] = float(r[f"capture_{k}"])
            entry[f"capture_{k}_deposit_ci"] = [
                float(r[f"capture_{k}_ci_low"]),
                float(r[f"capture_{k}_ci_high"]),
            ]
            entry[f"capture_{k}_block_ci"] = [
                float(r[f"block_capture_{k}_ci_low"]),
                float(r[f"block_capture_{k}_ci_high"]),
            ]
        rows.append(entry)
    return rows


def write_meta_json(
    cfg: GeoMineConfig,
    art_dir: Path,
) -> Path:
    """Write `<artifacts_dir>/meta.json` summarizing grid, counts, validation, and models."""
    grid_df = pd.read_parquet(art_dir / "grid.parquet")
    labels_df = pd.read_parquet(art_dir / "labels.parquet")

    valid_df = grid_df[grid_df["in_study_area"]]
    n_pos = int(
        valid_df[["cell_id"]]
        .merge(labels_df[["cell_id", "label"]], on="cell_id", how="left")["label"]
        .fillna(0)
        .sum()
    )

    cv_summary: list[dict[str, Any]] = []
    cv_path = art_dir / "cv_summary.parquet"
    if cv_path.exists():
        cv_summary = pd.read_parquet(cv_path).to_dict(orient="records")

    validation: dict[str, Any] = {}
    if cv_path.exists():
        s_df = pd.read_parquet(cv_path)
        pooled_models = _format_val_rows(s_df)
        bl_row = next((m for m in pooled_models if m["model"] == "baseline"), pooled_models[0])
        validation["headline"] = {
            "primary_model": "baseline",
            "scheme": "5-fold stratified 100 km spatial block CV (pooled within-fold ranks)",
            "n_deposits": int(s_df["n_deposits"].iloc[0]),
            "n_blocks": int(s_df["n_pos_blocks"].iloc[0]),
            "auc": bl_row["auc"],
            "auc_block_ci": bl_row["auc_block_ci"],
            "capture_5": bl_row["capture_5"],
            "capture_5_block_ci": bl_row["capture_5_block_ci"],
            "capture_10": bl_row["capture_10"],
            "capture_10_block_ci": bl_row["capture_10_block_ci"],
            "capture_20": bl_row["capture_20"],
            "capture_20_block_ci": bl_row["capture_20_block_ci"],
            "caveat": (
                "Indicative only: 25 positive cells in 8 spatial blocks across 2 districts; "
                "top models' 95% block-bootstrap CIs overlap."
            ),
        }
        validation["pooled"] = {
            "n_deposits": int(s_df["n_deposits"].iloc[0]),
            "n_blocks": int(s_df["n_pos_blocks"].iloc[0]),
            "models": pooled_models,
        }
    buf_path = art_dir / "cv_buffered.parquet"
    if buf_path.exists():
        b_df = pd.read_parquet(buf_path)
        validation["buffered_50km"] = {
            "n_deposits": int(b_df["n_deposits"].iloc[0]),
            "n_blocks": int(b_df["n_pos_blocks"].iloc[0]),
            "models": _format_val_rows(b_df),
        }
    lodo_path = art_dir / "cv_lodo.parquet"
    if lodo_path.exists():
        l_df = pd.read_parquet(lodo_path)
        validation["lodo"] = {
            "indicative_note": "indicative: 4 blocks per district",
            "transfers": _format_val_rows(l_df),
        }
    bl_abl_path = art_dir / "cv_baseline_ablations.parquet"
    if bl_abl_path.exists():
        ba_df = pd.read_parquet(bl_abl_path)
        validation["baseline_ablations"] = {
            "n_deposits": int(ba_df["n_deposits"].iloc[0]),
            "n_blocks": int(ba_df["n_pos_blocks"].iloc[0]),
            "models": _format_val_rows(ba_df),
        }

    artifacts = sorted(p.name for p in art_dir.iterdir() if p.is_file() and p.name != "meta.json")
    nrows = int(grid_df["row"].max() + 1)
    ncols = int(grid_df["col"].max() + 1)
    bounds_wgs84 = [
        [float(valid_df["lat"].min()), float(valid_df["lon"].min())],
        [float(valid_df["lat"].max()), float(valid_df["lon"].max())],
    ]

    meta = {
        "profile": cfg.grid.active_profile,
        "cell_size_m": cfg.grid.cell_size_m,
        "block_size_m": cfg.grid.block_size_m,
        "crs_metric": cfg.grid.crs_metric,
        "crs_source": cfg.grid.crs_source,
        "grid": {
            "crs": cfg.grid.crs_metric,
            "cell_size_m": cfg.grid.cell_size_m,
            "rows": nrows,
            "cols": ncols,
            "n_valid_cells": int(len(valid_df)),
            "bounds_wgs84": bounds_wgs84,
        },
        "config_hash": cfg.config_hash(),
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "counts": {
            "total_cells": int(len(grid_df)),
            "valid_cells": int(len(valid_df)),
            "spatial_blocks": int(valid_df["block_id"].nunique()),
            "positive_cells": n_pos,
        },
        "models": [
            {"id": "baseline", "version": "1.0.0", "role": "primary"},
            {"id": "logreg", "version": "1.0.0", "role": "comparator"},
            {"id": "ga_comprehensive", "version": "GA-2020", "role": "comparator"},
            {"id": "ga_consistent", "version": "GA-2020", "role": "comparator"},
        ],
        "validation": validation,
        "cv_summary": cv_summary,
        "limitations": [
            "Positive-unlabelled problem: unlabelled cells include barren ground and "
            "undiscovered deposits.",
            "Only 25 positive cells in 8 spatial blocks across 2 districts; top models' "
            "95% CIs overlap.",
            "LR does not transfer across districts (7/14 no_high_risk coefficients flip sign).",
            "Baseline inputs are GA criterion layers that may embed prior geological knowledge.",
        ],
        "artifacts": artifacts,
        "licence": "Contains data from Geoscience Australia, licensed under CC BY 4.0.",
        "attribution": "Contains data from Geoscience Australia, licensed under CC BY 4.0.",
    }

    out_path = art_dir / "meta.json"
    out_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return out_path


def run_explain(profile: str | None = None) -> tuple[Path, Path]:
    """Generate LR coefficients, per-cell explanation parquets, and meta.json."""
    cfg = load_config(profile=profile)
    assert cfg.paths.artifacts_dir is not None
    art_dir = cfg.paths.artifacts_dir

    features_df = pd.read_parquet(art_dir / "features.parquet")
    labels_df = pd.read_parquet(art_dir / "labels.parquet")
    grid_df = pd.read_parquet(art_dir / "grid.parquet")
    coverage_df = pd.read_parquet(art_dir / "coverage.parquet")
    ga_posthoc_df = _load_ga_posthoc(art_dir, grid_df["cell_id"])

    coef_df = compute_lr_coefficients(features_df, labels_df, grid_df)
    coef_path = art_dir / "lr_coefficients.parquet"
    coef_df.to_parquet(coef_path, index=False)

    dist_coef_df = compute_lr_district_coefficients(
        features_df, labels_df, grid_df, ablation="no_high_risk"
    )
    dist_coef_df.to_parquet(art_dir / "lr_district_coefficients.parquet", index=False)

    exp_bl = build_explain_baseline(cfg, features_df, coverage_df, grid_df, ga_posthoc_df)
    exp_bl.to_parquet(art_dir / "explain_baseline.parquet", index=False)

    exp_lr = build_explain_logreg(
        features_df, labels_df, coverage_df, grid_df, ga_posthoc_df, ablation="no_high_risk"
    )
    exp_lr.to_parquet(art_dir / "explain_logreg.parquet", index=False)

    meta_path = write_meta_json(cfg, art_dir)
    print(
        f"[explain] Wrote {coef_path}, explain_baseline.parquet, "
        f"explain_logreg.parquet, and {meta_path}"
    )
    return coef_path, meta_path
