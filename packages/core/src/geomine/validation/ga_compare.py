"""GA map comparison and Gate 3 validation report (Phase 5 + Gate 3).

Writes ``docs/validation.md`` with:
  - Pooled spatial-block CV metrics with 95% deposit-bootstrap CIs
  - Repeat-to-repeat variation across 3 block-to-fold assignment seeds
  - Per-fold diagnostics (folds <5 positives marked "not reliable")
  - Score distribution & tie-plateau diagnostics
  - Random-split CV contrast ("NOT a valid headline metric")
  - Failure analysis for positive cells ranking in the bottom 50%
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from geomine.config import GeoMineConfig, load_config
from geomine.features.registry import FAMILY_REGISTRY
from geomine.labels import REQUIRED_EXCEL_COLS, _snap_to_grid
from geomine.validation.metrics import capture_at_k


def load_comparison_scores(art_dir: Path) -> pd.DataFrame:
    """Load all prospectivity scores (ours + GA) into one wide DataFrame."""
    parts = []

    lr_path = art_dir / "scores_lr.parquet"
    if lr_path.exists():
        parts.append(pd.read_parquet(lr_path).set_index("cell_id"))

    baseline_path = art_dir / "scores_baseline.parquet"
    if baseline_path.exists():
        bl = pd.read_parquet(baseline_path)[["cell_id", "baseline_score"]]
        parts.append(bl.set_index("cell_id"))

    ga_path = art_dir / "ga_baseline.parquet"
    if ga_path.exists():
        ga = pd.read_parquet(ga_path)
        rename = {}
        if "IOCG_Final" in ga.columns:
            rename["IOCG_Final"] = "ga_comprehensive"
        if "IOCG_C" in ga.columns:
            rename["IOCG_C"] = "ga_consistent"
        ga = ga.rename(columns=rename)
        parts.append(ga.set_index("cell_id"))

    if not parts:
        raise FileNotFoundError(f"No score files found in {art_dir}")

    return pd.concat(parts, axis=1)


def top_k_overlap(
    scores_a: pd.Series,
    scores_b: pd.Series,
    k_pct: float = 10.0,
) -> float:
    """Fraction of top-K% cells shared between two score columns."""
    n = len(scores_a)
    n_top = max(1, int(n * k_pct / 100.0))
    top_a = set(scores_a.nlargest(n_top).index)
    top_b = set(scores_b.nlargest(n_top).index)
    return len(top_a & top_b) / n_top


def _ci_overlap_note(summary_df: pd.DataFrame) -> str:
    """Check whether top models' 95% AUC CIs overlap."""
    if len(summary_df) < 2:
        return "Insufficient models for CI comparison."
    top = summary_df.iloc[0]
    second = summary_df.iloc[1]
    overlaps = float(top["auc_ci_low"]) <= float(second["auc_ci_high"])
    if overlaps:
        return (
            f"All top models' 95% deposit-bootstrap AUC CIs overlap "
            f"(e.g. `{top['model']}` [{top['auc_ci_low']:.3f}, {top['auc_ci_high']:.3f}] vs "
            f"`{second['model']}` [{second['auc_ci_low']:.3f}, {second['auc_ci_high']:.3f}]); "
            f"no winner is declared."
        )
    return "Top model 95% AUC CI does not overlap with second-ranked model."


def _build_failure_rows(
    cfg: GeoMineConfig,
    art_dir: Path,
    grid_df: pd.DataFrame,
    features_df: pd.DataFrame,
    coverage_df: pd.DataFrame,
    scores_df: pd.DataFrame,
) -> list[dict[str, Any]]:
    """Find every positive deposit whose cell ranks in the bottom 50% under baseline or LR."""
    xlsx_path = cfg.paths.raw_dir / "149917_01_1.xlsx"
    if not xlsx_path.exists():
        return []

    raw = pd.read_excel(xlsx_path, sheet_name="Australia", usecols=REQUIRED_EXCEL_COLS)
    sa = cfg.grid.study_area
    in_fp = raw[
        raw["Longitude"].notna()
        & raw["Latitude"].notna()
        & (raw["Longitude"] >= sa.lon_min)
        & (raw["Longitude"] <= sa.lon_max)
        & (raw["Latitude"] >= sa.lat_min)
        & (raw["Latitude"] <= sa.lat_max)
    ].copy()
    filtered = in_fp[in_fp["Principal deposit type"].isin(set(cfg.labels.included_types))].copy()
    snapped = _snap_to_grid(filtered, grid_df, cfg)
    snapped = snapped[snapped["in_study_area"]].copy()

    # Percentile ranks across valid cells (0-100, higher = more prospective)
    valid_ids = set(grid_df.loc[grid_df["in_study_area"], "cell_id"])
    valid_scores = scores_df[scores_df.index.isin(valid_ids)].copy()
    bl_pct = valid_scores["baseline_score"].rank(method="average", pct=True) * 100.0
    lr_pct = valid_scores["score_no_high_risk"].rank(method="average", pct=True) * 100.0

    cov_map = coverage_df.set_index("cell_id")["coverage_flag"].to_dict()
    feat_map = features_df.set_index("cell_id")
    fam_cols = [s.family for s in FAMILY_REGISTRY if s.family in features_df.columns]

    failures: list[dict[str, Any]] = []
    for _, dep in snapped.iterrows():
        cid = str(dep["cell_id"])
        b_p = float(bl_pct.get(cid, np.nan))
        l_p = float(lr_pct.get(cid, np.nan))
        if b_p < 50.0 or l_p < 50.0:
            district = (
                "Tennant Creek" if float(dep["Longitude"]) < 137.0 else "Mount Isa / Cloncurry"
            )
            fvals = feat_map.loc[cid, fam_cols]
            active_fams = ", ".join(
                f"{c}={float(fvals[c]):.2f}"
                for c in fam_cols
                if pd.notna(fvals[c]) and fvals[c] > 0
            )
            failures.append(
                {
                    "deposit": str(dep["Deposit"]),
                    "type": str(dep["Principal deposit type"]),
                    "district": district,
                    "cell_id": cid,
                    "block_id": str(dep["block_id"]),
                    "baseline_pct": b_p,
                    "lr_pct": l_p,
                    "coverage_flag": cov_map.get(cid, "unknown"),
                    "active_families": active_fams or "none",
                }
            )
    return failures


def write_validation_report(cfg: GeoMineConfig, art_dir: Path, scores_df: pd.DataFrame) -> Path:
    """Write ``docs/validation.md`` from the current artifacts."""
    assert cfg.paths.docs_dir is not None
    summary_df = pd.read_parquet(art_dir / "cv_summary.parquet")
    pooled_df = pd.read_parquet(art_dir / "cv_pooled.parquet")
    fold_df = pd.read_parquet(art_dir / "cv_metrics.parquet")
    rand_df = pd.read_parquet(art_dir / "cv_random_contrast.parquet")
    dist_df = pd.read_parquet(art_dir / "score_distribution.parquet")
    grid_df = pd.read_parquet(art_dir / "grid.parquet")
    features_df = pd.read_parquet(art_dir / "features.parquet")
    coverage_df = pd.read_parquet(art_dir / "coverage.parquet")

    n_dep = int(summary_df["n_deposits"].iloc[0]) if len(summary_df) else 0
    lines: list[str] = [
        f"# GeoMine Validation Report (`{cfg.grid.active_profile}`, {cfg.grid.cell_size_m} m)",
        "",
        "## 1. Pooled Spatial Block CV Summary (Headline)",
        "",
        f"Evaluated on pooled within-fold percentile ranks across 5 `100 km` spatial blocks "
        f"(`n = {n_dep}` positive cells, `2000` deposit-bootstrap resamples for 95% CIs). "
        "Folds are stratified by positive count per block, which uses deposit labels for fold "
        "assignment only (never for features, scaling, imputation, or model fitting).",
        "",
        f"**CI overlap note**: {_ci_overlap_note(summary_df)}",
        "",
        "**Disclosures**:",
        "- The `no_high_risk` ablation was selected as primary *after* observing spatial CV "
        "results (specifically Fold 4 overfitting on `all_families`).",
        "- GA's `IOCG_C` shares direct input layers (`D3`, `S6`) with our features.",
        "- Equal baseline weights (`0.25` each) were set in `config/baseline_weights.yaml` "
        "before any evaluation (initial scaffold commit `d022ea8`).",
        "",
        "| Model | AUC [95% CI] | Capture@5% [95% CI] | "
        "Capture@10% [95% CI] | Capture@20% [95% CI] |",
        "|---|---:|---:|---:|---:|",
    ]
    for _, r in summary_df.iterrows():
        c5 = f"{r['capture_5'] * 100:.1f}% [{r['capture_5_ci_low'] * 100:.1f}, {r['capture_5_ci_high'] * 100:.1f}]"  # noqa: E501
        c10 = f"{r['capture_10'] * 100:.1f}% [{r['capture_10_ci_low'] * 100:.1f}, {r['capture_10_ci_high'] * 100:.1f}]"  # noqa: E501
        c20 = f"{r['capture_20'] * 100:.1f}% [{r['capture_20_ci_low'] * 100:.1f}, {r['capture_20_ci_high'] * 100:.1f}]"  # noqa: E501
        lines.append(
            f"| `{r['model']}` | {r['auc']:.3f} [{r['auc_ci_low']:.3f}, {r['auc_ci_high']:.3f}] "
            f"| {c5} | {c10} | {c20} |"
        )

    # Repeat-to-repeat variation
    lines.extend(
        [
            "",
            "## 2. Repeat-to-Repeat Variation (3 Block-Assignment Seeds: 42, 123, 456)",
            "",
            "| Model | Rep 0 AUC | Rep 1 AUC | Rep 2 AUC | "
            "Rep 0 Cap@10% | Rep 1 Cap@10% | Rep 2 Cap@10% |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for model, grp in pooled_df.groupby("model"):
        g = grp.sort_values("repeat")
        aucs = g["auc"].tolist()
        caps = g["capture_10"].tolist()
        if len(aucs) == 3:
            lines.append(
                f"| `{model}` | {aucs[0]:.3f} | {aucs[1]:.3f} | {aucs[2]:.3f} | "
                f"{caps[0] * 100:.1f}% | {caps[1] * 100:.1f}% | {caps[2] * 100:.1f}% |"
            )

    # Score distribution & ties
    lines.extend(
        [
            "",
            "## 3. Score Distribution & Tie Plateaus",
            "",
            "| Model | Unique Scores | Largest Tie Plateau (cells) | Largest Plateau (%) |",
            "|---|---:|---:|---:|",
        ]
    )
    for _, r in dist_df.iterrows():
        lines.append(
            f"| `{r['model']}` | {int(r['n_unique']):,} | "
            f"{int(r['largest_tie_plateau']):,} | {r['largest_tie_pct']:.2f}% |"
        )

    # Random-split CV contrast
    lines.extend(
        [
            "",
            "## 4. Random-Split CV Contrast (NOT a valid headline metric)",
            "",
            "Random cell-level splitting leaks spatially autocorrelated neighbours:",
            "",
            "| Model | Random-CV AUC [95% CI] | Random Cap@5% | Random Cap@10% | Random Cap@20% |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for _, r in rand_df.iterrows():
        c5, c10, c20 = r["capture_5"] * 100, r["capture_10"] * 100, r["capture_20"] * 100
        lines.append(
            f"| `{r['model']}` | {r['auc']:.3f} [{r['auc_ci_low']:.3f}, {r['auc_ci_high']:.3f}] | "
            f"{c5:.1f}% | {c10:.1f}% | {c20:.1f}% |"
        )

    # Per-fold diagnostics (repeat 0)
    lines.extend(
        [
            "",
            "## 5. Per-Fold Diagnostics (Repeat 0)",
            "",
            "| Model | Fold | Positives | Reliability | Fold AUC | Fold Cap@10% |",
            "|---|---:|---:|---|---:|---:|",
        ]
    )
    f0 = fold_df[fold_df["repeat"] == 0]
    for _, r in f0.iterrows():
        lines.append(
            f"| `{r['model']}` | {int(r['fold'])} | {int(r['n_positive'])} | "
            f"{r['reliability_note']} | {r['auc']:.3f} | {r['capture_10'] * 100:.1f}% |"
        )

    # Failure analysis
    failures = _build_failure_rows(cfg, art_dir, grid_df, features_df, coverage_df, scores_df)
    lines.extend(
        [
            "",
            "## 6. Failure Analysis (Positives Ranking in Bottom 50%)",
            "",
            f"Total positive deposits ranking below the 50th percentile under `baseline` or "
            f"`no_high_risk` LR: **{len(failures)}**.",
            "",
            "| Deposit | Type | District | Cell ID | Block | "
            "Baseline %ile | LR %ile | Coverage | Active Families |",
            "|---|---|---|---|---|---:|---:|---|---|",
        ]
    )
    for f in failures:
        lines.append(
            f"| {f['deposit']} | {f['type']} | {f['district']} | `{f['cell_id']}` | "
            f"`{f['block_id']}` | {f['baseline_pct']:.1f}% | {f['lr_pct']:.1f}% | "
            f"`{f['coverage_flag']}` | {f['active_families']} |"
        )

    out_path = cfg.paths.docs_dir / "validation.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def run_ga_compare(profile: str | None = None) -> pd.DataFrame:
    """Compare all models on the full valid set and write ``docs/validation.md``."""
    cfg = load_config(profile=profile)
    assert cfg.paths.artifacts_dir is not None

    art_dir = cfg.paths.artifacts_dir
    labels_path = art_dir / "labels.parquet"
    grid_path = art_dir / "grid.parquet"

    if not labels_path.exists() or not grid_path.exists():
        raise FileNotFoundError("Run pipeline steps first.")

    labels_df = pd.read_parquet(labels_path)
    grid_df = pd.read_parquet(grid_path)

    valid_cell_ids = set(grid_df.loc[grid_df["in_study_area"], "cell_id"])
    pos_cells = set(labels_df.loc[labels_df["label"] == 1, "cell_id"])

    scores_df = load_comparison_scores(art_dir)
    scores_df = scores_df[scores_df.index.isin(valid_cell_ids)]

    y = scores_df.index.isin(pos_cells).astype(int)

    rows = []
    for col in scores_df.columns:
        sc = scores_df[col].fillna(0.0).to_numpy()
        rows.append(
            {
                "model": col,
                "capture_5": capture_at_k(y, sc, 5.0),
                "capture_10": capture_at_k(y, sc, 10.0),
                "capture_20": capture_at_k(y, sc, 20.0),
            }
        )

    result = pd.DataFrame(rows)
    print("[ga_compare] Full-data prospectivity comparison (tie-aware):")
    print(result.to_string(index=False))

    val_path = write_validation_report(cfg, art_dir, scores_df)
    print(f"[ga_compare] Wrote {val_path}")
    return result
