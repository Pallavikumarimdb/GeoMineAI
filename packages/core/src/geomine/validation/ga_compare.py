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
from geomine.features.registry import COMPONENT_FAMILIES, FAMILY_REGISTRY, HIGH_RISK_FAMILIES
from geomine.labels import REQUIRED_EXCEL_COLS, _snap_to_grid
from geomine.models.baseline import compute_baseline_scores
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
    """Check whether the top two models' 95% deposit-bootstrap AUC CIs overlap."""
    if len(summary_df) < 2:
        return "Insufficient models for CI comparison."
    top = summary_df.iloc[0]
    second = summary_df.iloc[1]
    overlaps = float(top["auc_ci_low"]) <= float(second["auc_ci_high"])
    if overlaps:
        return (
            f"The top two models' 95% deposit-bootstrap AUC CIs overlap "
            f"(`{top['model']}` [{top['auc_ci_low']:.3f}, {top['auc_ci_high']:.3f}] vs "
            f"`{second['model']}` [{second['auc_ci_low']:.3f}, {second['auc_ci_high']:.3f}]); "
            f"no winner is declared."
        )
    return "The top two models' 95% deposit-bootstrap AUC CIs do not overlap."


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
    n_pos_blocks = int(summary_df["n_pos_blocks"].iloc[0]) if len(summary_df) else 0
    lines: list[str] = [
        f"# GeoMine Validation Report (`{cfg.grid.active_profile}`, {cfg.grid.cell_size_m} m)",
        "",
        "## 1. Pooled Spatial Block CV Summary (Headline)",
        "",
        f"Evaluated on pooled within-fold percentile ranks across 5 `100 km` spatial blocks "
        f"(`n = {n_dep}` positive cells in `{n_pos_blocks}` positive blocks, `2000` bootstrap "
        "resamples). Stratified fold assignment spreads adjacent positive blocks across folds "
        "(using deposit labels for fold assignment only, never for features, scaling, imputation, "
        "or model fitting).",
        "",
        "Both **deposit-level** and **block-level cluster** bootstrap 95% CIs are reported below. "
        "**Block-level CIs are the more honest uncertainty estimate** because deposits within the "
        f"same `100 km` block are spatially clustered (effective sample size is {n_pos_blocks} "
        f"blocks, not {n_dep} independent deposits).",
        "",
        f"**CI overlap note**: {_ci_overlap_note(summary_df)}",
        "",
        "**Disclosures**:",
        "- The `no_high_risk` ablation was chosen as the headline regression variant *after* "
        "observing spatial CV results (specifically Fold 4 overfitting on `all_families`).",
        "- Regularisation `C` was left at the scikit-learn default (`C = 1.0`); combined with "
        "`class_weight='balanced'` on ~193,000 cells, L2 regularisation is effectively negligible.",
        "- GA's `IOCG_C` shares direct input layers (`D3`, `S6`) with our features. Comparator "
        "tag `GA-2020` is verified against `Metadata Statement180920.docx` in GA eCat `130587` "
        "(Murr et al., copyright 2019, last revision `18/09/2020`).",
        "- Equal baseline weights (`0.25` each) were set in `config/baseline_weights.yaml` "
        "before any evaluation (initial scaffold commit `d022ea8`).",
        "",
        "| Model | AUC | Deposit 95% CI | Block 95% CI | Cap@5% [Block CI] | "
        "Cap@10% [Block CI] | Cap@20% [Block CI] |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in summary_df.iterrows():
        dep_ci = f"[{r['auc_ci_low']:.3f}, {r['auc_ci_high']:.3f}]"
        blk_ci = f"[{r['block_auc_ci_low']:.3f}, {r['block_auc_ci_high']:.3f}]"
        c5 = f"{r['capture_5'] * 100:.1f}% [{r['block_capture_5_ci_low'] * 100:.1f}, {r['block_capture_5_ci_high'] * 100:.1f}]"  # noqa: E501
        c10 = f"{r['capture_10'] * 100:.1f}% [{r['block_capture_10_ci_low'] * 100:.1f}, {r['block_capture_10_ci_high'] * 100:.1f}]"  # noqa: E501
        c20 = f"{r['capture_20'] * 100:.1f}% [{r['block_capture_20_ci_low'] * 100:.1f}, {r['block_capture_20_ci_high'] * 100:.1f}]"  # noqa: E501
        lines.append(
            f"| `{r['model']}` | {r['auc']:.3f} | {dep_ci} | {blk_ci} | {c5} | {c10} | {c20} |"
        )

    # Repeat-to-repeat variation
    lines.extend(
        [
            "",
            "## 2. Repeat-to-Repeat Variation (3 Block-Assignment Seeds: 42, 123, 456)",
            "",
            "Note: The 3 repeats vary little because stratified fold assignment spreads adjacent "
            "positive blocks across folds and the largest positive blocks (8 and 3 positive cells) "
            "remain fixed in folds 0 and 3.",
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
            f"`no_high_risk` LR (in-sample): **{len(failures)}**.",
            "",
            "| Deposit | Type | District | Cell ID | Block | "
            "Baseline %ile | LR (in-sample) %ile | Coverage | Active Families |",
            "|---|---|---|---|---|---:|---:|---|---|",
        ]
    )
    for f in failures:
        lines.append(
            f"| {f['deposit']} | {f['type']} | {f['district']} | `{f['cell_id']}` | "
            f"`{f['block_id']}` | {f['baseline_pct']:.1f}% | {f['lr_pct']:.1f}% | "
            f"`{f['coverage_flag']}` | {f['active_families']} |"
        )

    # 7. Buffered spatial CV (50 km exclusion) & cross-block <=20 km pairs
    buf_path = art_dir / "cv_buffered.parquet"
    buf_folds_path = art_dir / "cv_buffered_folds.parquet"
    pairs_path = art_dir / "cross_block_pairs.parquet"
    if buf_path.exists():
        buf_df = pd.read_parquet(buf_path).set_index("model")
        unbuf_df = summary_df.set_index("model")
        n_skip = (
            int(buf_df["n_skipped_folds"].iloc[0]) if "n_skipped_folds" in buf_df.columns else 0
        )
        n_buf_dep = int(buf_df["n_deposits"].iloc[0]) if len(buf_df) else 0
        lines.extend(
            [
                "",
                "## 7. Buffered Spatial CV (50 km Exclusion) vs Unbuffered (100 km Blocks)",
                "",
                f"Folds skipped because 50 km buffer removed all training positives: **{n_skip}** "
                f"(all models evaluated on the same remaining **{n_buf_dep}** held-out deposits; "
                f"unbuffered column has `n = {n_dep}` deposits; buffered LR folds train on only "
                f"`4–18` positives).",
                "",
            ]
        )
        if buf_folds_path.exists():
            bf_df = pd.read_parquet(buf_folds_path)
            lines.extend(
                [
                    "| Fold | Test Positive Blocks | Test Pos | Train Pos Before Buffer | "
                    "Train Pos After 50 km Buffer | Status |",
                    "|---:|---|---:|---:|---:|---|",
                ]
            )
            for _, bf in bf_df.iterrows():
                status = "SKIPPED (0 train pos)" if bf["skipped"] else "ok"
                lines.append(
                    f"| {int(bf['fold'])} | `{bf['test_pos_blocks']}` | "
                    f"{int(bf['n_test_pos'])} | {int(bf['train_pos_before'])} | "
                    f"{int(bf['train_pos_after'])} | {status} |"
                )
            lines.append("")

        lines.extend(
            [
                f"| Model | Unbuffered (n={n_dep}) AUC [Block CI] | "
                f"50 km Buffered (n={n_buf_dep}) AUC [Block CI] | "
                f"Unbuf Cap@10% | Buffered Cap@10% |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for model in unbuf_df.index:
            u = unbuf_df.loc[model]
            b = buf_df.loc[model]
            lines.append(
                f"| `{model}` | {u['auc']:.3f} [{u['block_auc_ci_low']:.3f}, "
                f"{u['block_auc_ci_high']:.3f}] | {b['auc']:.3f} "
                f"[{b['block_auc_ci_low']:.3f}, {b['block_auc_ci_high']:.3f}] | "
                f"{u['capture_10'] * 100:.1f}% | {b['capture_10'] * 100:.1f}% |"
            )
    if pairs_path.exists():
        pairs_df = pd.read_parquet(pairs_path)
        n_diff_fold = int((~pairs_df["same_fold"]).sum()) if len(pairs_df) else 0
        lines.extend(
            [
                "",
                f"Cross-block positive pairs `<= 20 km` apart: **{len(pairs_df)}** "
                f"(assigned to **different** folds in Repeat 0: **{n_diff_fold}**).",
            ]
        )

    # 8. Leave-One-District-Out (LODO)
    lodo_path = art_dir / "cv_lodo.parquet"
    if lodo_path.exists():
        lodo_df = pd.read_parquet(lodo_path)
        lines.extend(
            [
                "",
                "## 8. Leave-One-District-Out Transfer (Extra, Clearly Labelled)",
                "",
                "Train on Tennant Creek (`lon < 137`, 15 positives) -> test Cloncurry-Mount Isa "
                "(10 positives), and reverse. Block CIs are **indicative: 4 blocks per district**.",
                "",
                "| Transfer | Model | n_dep | AUC [Indicative Block CI: 4 blocks] | "
                "Cap@5% | Cap@10% | Cap@20% |",
                "|---|---|---:|---:|---:|---:|---:|",
            ]
        )
        for _, r in lodo_df.iterrows():
            lines.append(
                f"| {r['transfer']} | `{r['model']}` | {int(r['n_deposits'])} | "
                f"{r['auc']:.3f} [{r['block_auc_ci_low']:.3f}, {r['block_auc_ci_high']:.3f}] | "
                f"{r['capture_5'] * 100:.1f}% | {r['capture_10'] * 100:.1f}% | "
                f"{r['capture_20'] * 100:.1f}% |"
            )

    # 9. Per-district metrics
    pd_path = art_dir / "cv_per_district.parquet"
    if pd_path.exists():
        pd_df = pd.read_parquet(pd_path)
        lines.extend(
            [
                "",
                "## 9. Per-District Held-Out Metrics (Repeat 0 Spatial CV)",
                "",
                "| District | Model | n_dep | AUC [Indicative Block CI: 4 blocks] | "
                "Cap@5% | Cap@10% | Cap@20% |",
                "|---|---|---:|---:|---:|---:|---:|",
            ]
        )
        for _, r in pd_df.iterrows():
            lines.append(
                f"| {r['district']} | `{r['model']}` | {int(r['n_deposits'])} | "
                f"{r['auc']:.3f} [{r['block_auc_ci_low']:.3f}, {r['block_auc_ci_high']:.3f}] | "
                f"{r['capture_5'] * 100:.1f}% | {r['capture_10'] * 100:.1f}% | "
                f"{r['capture_20'] * 100:.1f}% |"
            )

    # 10. Baseline ablations (no fitting on deposits)
    bl_abl_path = art_dir / "cv_baseline_ablations.parquet"
    bl_lodo_path = art_dir / "cv_baseline_lodo.parquet"
    if bl_abl_path.exists():
        bl_abl = pd.read_parquet(bl_abl_path)
        lines.extend(
            [
                "",
                "## 10. Baseline Ablations (Zero Fitting on Deposits)",
                "",
                "| Baseline Variant | AUC [Block 95% CI] | Cap@5% | Cap@10% | Cap@20% |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for _, r in bl_abl.iterrows():
            lines.append(
                f"| `{r['model']}` | {r['auc']:.3f} "
                f"[{r['block_auc_ci_low']:.3f}, {r['block_auc_ci_high']:.3f}] | "
                f"{r['capture_5'] * 100:.1f}% | {r['capture_10'] * 100:.1f}% | "
                f"{r['capture_20'] * 100:.1f}% |"
            )
        all_auc = float(bl_abl.loc[bl_abl["model"] == "baseline_all_18", "auc"].iloc[0])
        nh_auc = float(bl_abl.loc[bl_abl["model"] == "baseline_no_high_risk", "auc"].iloc[0])
        if nh_auc < all_auc - 0.05:
            lines.append(
                f"\n**Note**: Removing the 4 high-risk families (`baseline_no_high_risk`, AUC "
                f"{nh_auc:.3f}) is substantially worse than `baseline_all_18` (AUC {all_auc:.3f})."
            )
        else:
            lines.append(
                f"\n**Note**: Removing the 4 high-risk families (`baseline_no_high_risk`, AUC "
                f"{nh_auc:.3f}) changes AUC by `{nh_auc - all_auc:+.3f}` vs `baseline_all_18` "
                f"({all_auc:.3f})."
            )
    if bl_lodo_path.exists():
        bl_lodo = pd.read_parquet(bl_lodo_path)
        lines.extend(
            [
                "",
                "### Baseline Ablations: Per-District Performance of Fixed-Weight Score "
                "(No Fitting, Not Transfer)",
                "",
                "Evaluated on each district without fitting "
                "(indicative Block CIs: 4 blocks per district):",
                "",
                "| Transfer | Baseline Variant | AUC [Indicative Block CI] | Cap@10% | Cap@20% |",
                "|---|---|---:|---:|---:|",
            ]
        )
        for _, r in bl_lodo.iterrows():
            lines.append(
                f"| {r['transfer']} | `{r['model']}` | {r['auc']:.3f} "
                f"[{r['block_auc_ci_low']:.3f}, {r['block_auc_ci_high']:.3f}] | "
                f"{r['capture_10'] * 100:.1f}% | {r['capture_20'] * 100:.1f}% |"
            )

    # 11. LR Standardized Coefficients Across Districts
    dcoef_path = art_dir / "lr_district_coefficients.parquet"
    if dcoef_path.exists():
        dc_df = pd.read_parquet(dcoef_path)
        n_flips = int(dc_df["sign_flip_tc_vs_mt_isa"].sum())
        lines.extend(
            [
                "",
                "## 11. LR Standardized Coefficients by District (`no_high_risk`)",
                "",
                f"Comparing standardized logistic-regression weights fitted on Tennant Creek "
                f"only, Cloncurry-Mount Isa only, and all data (**{n_flips}** of "
                f"{len(dc_df)} families flip sign between districts, with coefficient magnitudes "
                f"up to `~12` on only `10–15` positives per district — unstable and consistent "
                f"with overfitting/collinearity, not proof of geological differences):",
                "",
                "| Family | Component | Coef (TC) | Coef (Mt Isa) | Coef (All) | Sign Flip? |",
                "|---|---|---:|---:|---:|---|",
            ]
        )
        for _, r in dc_df.iterrows():
            flip = "YES" if r["sign_flip_tc_vs_mt_isa"] else "no"
            lines.append(
                f"| `{r['family']}` | {r['component']} | {r['coef_tc']:+.3f} | "
                f"{r['coef_mt_isa']:+.3f} | {r['coef_all']:+.3f} | {flip} |"
            )

    # 12. Plain-language scope paragraph
    lines.extend(
        [
            "",
            f"## 12. What {n_dep} Positives in 2 Districts Can and Cannot Support",
            "",
            f"With only {n_dep} positive grid cells concentrated in {n_pos_blocks} spatial blocks "
            "across two mineralised districts (Tennant Creek and Cloncurry-Mount Isa), this "
            "prototype can test whether broad mineral-system proxies rank known IOCG districts "
            "above the regional background and can expose obvious overfitting (such as "
            "`all_families` collapsing on sparse alteration layers in Fold 4). It **cannot** "
            "reliably distinguish small AUC differences between top-performing models (the top two "
            "models' 95% deposit-bootstrap and block-bootstrap CIs overlap), cannot support "
            "fine-grained feature selection or hyperparameter tuning, and cannot guarantee "
            "transferability to greenfield areas outside these two well-mapped districts—"
            "especially because unlabelled cells include both true barren ground and undiscovered "
            "deposits.",
        ]
    )

    # 13. Target sensitivity to high-risk families (T1a, T3, S4, S5)
    exp_bl_path = art_dir / "explain_baseline.parquet"
    dep_path = art_dir / "deposits.parquet"
    if exp_bl_path.exists():
        from scipy.spatial import cKDTree

        vg = grid_df[grid_df["in_study_area"]].reset_index(drop=True)
        vf = features_df[grid_df["in_study_area"].to_numpy()].reset_index(drop=True)
        weights = {k: v for k, v in cfg.baseline_weights.weights.items()}
        eps = cfg.baseline_weights.eps
        s_all = compute_baseline_scores(vf, COMPONENT_FAMILIES, weights, eps=eps)
        comp_nhr = {
            c: [f for f in fams if f not in HIGH_RISK_FAMILIES]
            for c, fams in COMPONENT_FAMILIES.items()
        }
        s_nhr = compute_baseline_scores(vf, comp_nhr, weights, eps=eps)
        pct_all = s_all.rank(method="average", pct=True) * 100.0
        pct_nhr = s_nhr.rank(method="average", pct=True) * 100.0

        n_top5 = max(1, int(len(vf) * 0.05))
        top5_all = set(vf.loc[s_all.nlargest(n_top5).index, "cell_id"])
        top5_nhr = set(vf.loc[s_nhr.nlargest(n_top5).index, "cell_id"])
        ov_n = len(top5_all & top5_nhr)
        ov_pct = 100.0 * ov_n / n_top5

        exp_bl = pd.read_parquet(exp_bl_path).set_index("cell_id")
        if dep_path.exists():
            deps = pd.read_parquet(dep_path)
            dep_xy = deps[["cell_id"]].merge(vg[["cell_id", "x_m", "y_m"]], on="cell_id").dropna()
            dep_tree = cKDTree(dep_xy[["x_m", "y_m"]].to_numpy(dtype=np.float64))
            dists_km = (
                dep_tree.query(vg[["x_m", "y_m"]].to_numpy(dtype=np.float64), k=1)[0] / 1000.0
            )
        else:
            dists_km = np.full(len(vg), 1e6)

        cand_idx = np.where(dists_km >= 10.0)[0]
        order = cand_idx[np.argsort(s_all.to_numpy()[cand_idx])[::-1]]
        sel_idx: list[int] = []
        x_m = vg["x_m"].to_numpy(dtype=np.float64)
        y_m = vg["y_m"].to_numpy(dtype=np.float64)
        for idx in order:
            if sel_idx:
                dx = x_m[sel_idx] - x_m[idx]
                dy = y_m[sel_idx] - y_m[idx]
                if np.any(dx * dx + dy * dy < 20_000.0**2):
                    continue
            sel_idx.append(int(idx))
            if len(sel_idx) >= 10:
                break

        hr_set = set(HIGH_RISK_FAMILIES)
        lines.extend(
            [
                "",
                "## 13. Target Sensitivity to High-Risk Families",
                "",
                f"- **Top 5% cell overlap** (`baseline_all_18` vs `baseline_no_high_risk`, "
                f"excluding `S4, S5, T1a, T3`): **{ov_n:,} / {n_top5:,}** (**{ov_pct:.1f}%**).",
            ]
        )
        t_rows: list[str] = []
        n_hr_top3 = 0
        for r_idx, idx in enumerate(sel_idx, start=1):
            cid = str(vg.iloc[idx]["cell_id"])
            drv_str = str(exp_bl.loc[cid, "top_3_drivers"])
            top_fams = [tok.split(" ")[0] for tok in drv_str.split("; ") if tok]
            has_hr = any(f in hr_set for f in top_fams)
            if has_hr:
                n_hr_top3 += 1
            p_a = float(pct_all.iloc[idx])
            p_n = float(pct_nhr.iloc[idx])
            t_rows.append(
                f"| {r_idx} | `{cid}` | {', '.join(top_fams)} | {'yes' if has_hr else 'no'} | "
                f"{p_a:.2f} | {p_n:.2f} ({p_n - p_a:+.2f}) |"
            )
        lines.extend(
            [
                f"- **Current top 10 targets with `T1a`, `T3`, `S4`, or `S5` in top-3 drivers**: "
                f"**{n_hr_top3} / {len(sel_idx)}**.",
                "",
                "| Rank | Cell ID | Top-3 Drivers | High-Risk in Top-3? | Pct (`all_18`) | "
                "Pct (`no_high_risk`) |",
                "|---:|---|---|---|---:|---:|",
                *t_rows,
            ]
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
