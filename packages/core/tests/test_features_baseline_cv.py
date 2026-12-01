"""Unit tests for Phase 3 (features), Phase 4 (baseline), and Phase 5 (spatial CV & LR)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from geomine.config import load_config
from geomine.features.extract import _aggregate_tiers
from geomine.features.registry import (
    COMPONENT_FAMILIES,
    FAMILY_BY_NAME,
    FAMILY_REGISTRY,
    HIGH_RISK_FAMILIES,
    LOW_RISK_FAMILIES,
)
from geomine.models.baseline import compute_baseline_scores, decompose_contributions
from geomine.models.explain import (
    build_explain_baseline,
    build_explain_logreg,
    compute_lr_coefficients,
)
from geomine.models.logreg import _ablation_columns
from geomine.validation.metrics import capture_at_k, evaluate_fold
from geomine.validation.spatial_cv import get_fold_assignments, spatial_block_cv_splits


def test_registry_has_18_families_and_valid_agg_rules() -> None:
    assert len(FAMILY_REGISTRY) == 18
    assert set(HIGH_RISK_FAMILIES) == {"S4", "S5", "T1a", "T3"}
    assert set(LOW_RISK_FAMILIES) == {"S1", "S6", "D3", "P3", "P4"}
    assert FAMILY_BY_NAME["T1b"].agg == "sum_clip"
    assert FAMILY_BY_NAME["T1c"].agg == "sum_clip"
    assert FAMILY_BY_NAME["P2"].agg == "sum_clip"
    assert FAMILY_BY_NAME["S3"].agg == "max"
    assert FAMILY_BY_NAME["D1"].agg == "max"
    assert FAMILY_BY_NAME["D2"].agg == "max"


def test_aggregate_tiers_rules() -> None:
    a = np.array([0.6, 0.7, 0.0], dtype=np.float64)
    b = np.array([0.5, 0.2, 0.3], dtype=np.float64)

    np.testing.assert_allclose(_aggregate_tiers([a, b], "sum_clip"), [1.0, 0.9, 0.3])
    np.testing.assert_allclose(_aggregate_tiers([a, b], "max"), [0.6, 0.7, 0.3])
    np.testing.assert_allclose(_aggregate_tiers([a], "passthrough"), a)


def test_baseline_geometric_mean_and_logit_decomposition() -> None:
    fams = [s.family for s in FAMILY_REGISTRY]
    row0 = {f: 0.5 for f in fams}
    row0["cell_id"] = "c_0_0"
    row1 = {f: 0.0 for f in fams}
    row1["cell_id"] = "c_0_1"
    row_nan = {f: np.nan for f in fams}
    row_nan["cell_id"] = "c_0_2"

    df = pd.DataFrame([row0, row1, row_nan])
    weights = {"source": 0.25, "energy": 0.25, "pathway": 0.25, "deposition": 0.25}

    scores = compute_baseline_scores(df, COMPONENT_FAMILIES, weights, eps=0.05)
    assert scores.iloc[0] == pytest.approx(50.0, rel=1e-9)
    assert scores.iloc[1] == pytest.approx(5.0, rel=1e-9)
    assert np.isnan(scores.iloc[2])

    # Logit decomposition contributions must sum to total_log (and normalized to 1.0)
    decomp = decompose_contributions(df.iloc[:2], COMPONENT_FAMILIES, weights, eps=0.05)
    comps = ["source", "energy", "pathway", "deposition"]
    for idx in range(2):
        r = decomp.iloc[idx]
        frac_sum = sum(r[c] / r["total_log"] for c in comps)
        assert frac_sum == pytest.approx(1.0, abs=1e-9)


def test_spatial_block_cv_disjoint_blocks_and_stratified_positives() -> None:
    # Build synthetic 10 blocks: 6 with positives, 4 without
    rows = []
    labels = []
    for b in range(10):
        for i in range(5):
            cid = f"c_{b}_{i}"
            rows.append(
                {
                    "cell_id": cid,
                    "block_id": f"b_{b}_0",
                    "in_study_area": True,
                }
            )
            labels.append({"cell_id": cid, "label": 1 if (b < 6 and i == 0) else 0})

    grid_df = pd.DataFrame(rows)
    labels_df = pd.DataFrame(labels)

    fold_df = get_fold_assignments(grid_df, labels_df, n_folds=5, seed=42)
    # Every fold should have at least 1 positive
    pos_per_fold = fold_df.groupby("fold")["label"].sum()
    assert (pos_per_fold >= 1).all()

    # Train and test blocks must be completely disjoint in every fold
    for train_idx, test_idx in spatial_block_cv_splits(grid_df, labels_df, n_folds=5, seed=42):
        train_blocks = set(grid_df.iloc[train_idx]["block_id"])
        test_blocks = set(grid_df.iloc[test_idx]["block_id"])
        assert train_blocks.isdisjoint(test_blocks)


def test_ablation_columns_and_capture_at_k() -> None:
    all_fams = [s.family for s in FAMILY_REGISTRY]
    assert len(_ablation_columns("all_families", all_fams)) == 18
    assert len(_ablation_columns("no_high_risk", all_fams)) == 14
    assert len(_ablation_columns("low_risk_only", all_fams)) == 5

    y = np.array([1, 0, 0, 0, 1, 0, 0, 0, 0, 0])
    scores = np.array([0.9, 0.1, 0.2, 0.3, 0.8, 0.4, 0.5, 0.6, 0.0, 0.05])
    assert capture_at_k(y, scores, 20.0) == pytest.approx(1.0)
    fold_res = evaluate_fold(y, scores, fold=0, model_name="test")
    assert fold_res["auc"] == pytest.approx(1.0)


def test_compute_lr_coefficients_returns_all_ablations() -> None:
    rng = np.random.default_rng(0)
    fams = [s.family for s in FAMILY_REGISTRY]
    n = 40
    data = {f: rng.uniform(0, 1, size=n) for f in fams}
    data["cell_id"] = [f"c_0_{i}" for i in range(n)]
    features_df = pd.DataFrame(data)
    grid_df = pd.DataFrame(
        {
            "cell_id": data["cell_id"],
            "block_id": [f"b_{i % 5}_0" for i in range(n)],
            "in_study_area": [True] * n,
        }
    )
    labels_df = pd.DataFrame(
        {
            "cell_id": data["cell_id"],
            "label": [1 if i < 6 else 0 for i in range(n)],
        }
    )
    coef_df = compute_lr_coefficients(features_df, labels_df, grid_df)
    assert set(coef_df["ablation"].unique()) == {"all_families", "no_high_risk", "low_risk_only"}
    assert len(coef_df) == 18 + 14 + 5
    assert (coef_df["odds_ratio"] > 0).all()


def test_capture_at_k_tie_handling() -> None:
    y = np.array([1, 0, 0, 0, 1, 0, 0, 0, 0, 0])
    # (a) Constant score -> capture ~= area fraction
    const_scores = np.ones(10)
    assert capture_at_k(y, const_scores, 20.0) == pytest.approx(0.20, abs=1e-9)
    assert capture_at_k(y, const_scores, 50.0) == pytest.approx(0.50, abs=1e-9)
    # (b) Perfect score -> 100%
    perfect_scores = np.where(y == 1, 1.0, 0.0)
    assert capture_at_k(y, perfect_scores, 20.0) == pytest.approx(1.0, abs=1e-9)
    # (c) Reversed score -> 0%
    reversed_scores = np.where(y == 1, 0.0, 1.0)
    assert capture_at_k(y, reversed_scores, 20.0) == pytest.approx(0.0, abs=1e-9)


def test_per_cell_explanations_exact_additivity() -> None:
    cfg = load_config(profile="dev")
    rng = np.random.default_rng(7)
    fams = [s.family for s in FAMILY_REGISTRY]
    n = 30
    data = {f: rng.uniform(0.0, 1.0, size=n) for f in fams}
    data["cell_id"] = [f"c_0_{i}" for i in range(n)]
    features_df = pd.DataFrame(data)
    grid_df = pd.DataFrame(
        {
            "cell_id": data["cell_id"],
            "block_id": [f"b_{i % 5}_0" for i in range(n)],
            "in_study_area": [True] * n,
        }
    )
    labels_df = pd.DataFrame(
        {
            "cell_id": data["cell_id"],
            "label": [1 if i < 5 else 0 for i in range(n)],
        }
    )
    coverage_df = pd.DataFrame(
        {
            "cell_id": data["cell_id"],
            "has_geology": [True] * n,
            "has_geophysics": [True] * n,
            "has_crustal": [True] * n,
            "coverage_flag": ["geology_mapping|geophysics|crustal_model"] * n,
        }
    )
    ga_posthoc = pd.DataFrame(
        {
            "cell_id": data["cell_id"],
            "ga_comprehensive_score": np.zeros(n),
            "ga_consistent_score": np.zeros(n),
        }
    )

    exp_bl = build_explain_baseline(cfg, features_df, coverage_df, grid_df, ga_posthoc)
    ln_cols = [f"ln_contrib_{c}" for c in ("source", "energy", "pathway", "deposition")]
    expected_ln = np.log(exp_bl["score"].to_numpy() / 100.0)
    np.testing.assert_allclose(exp_bl[ln_cols].sum(axis=1).to_numpy(), expected_ln, atol=1e-9)
    fam_contrib_cols = [f"contrib_{s.family}" for s in FAMILY_REGISTRY]
    np.testing.assert_allclose(
        exp_bl["floor_log_term"].to_numpy() + exp_bl[fam_contrib_cols].sum(axis=1).to_numpy(),
        expected_ln,
        atol=1e-9,
    )

    exp_lr = build_explain_logreg(
        features_df, labels_df, coverage_df, grid_df, ga_posthoc, ablation="no_high_risk"
    )
    contrib_cols = [c for c in exp_lr.columns if c.startswith("contrib_")]
    logit_reconstructed = (
        exp_lr[contrib_cols].sum(axis=1).to_numpy() + exp_lr["intercept"].to_numpy()
    )
    np.testing.assert_allclose(logit_reconstructed, exp_lr["logit"].to_numpy(), atol=1e-9)
    prob_reconstructed = 1.0 / (1.0 + np.exp(-logit_reconstructed))
    np.testing.assert_allclose(prob_reconstructed, exp_lr["score"].to_numpy(), atol=1e-9)


def test_baseline_gain_attribution_and_thin_high_score_regression() -> None:
    cfg = load_config(profile="dev")
    fams = [s.family for s in FAMILY_REGISTRY]

    # Row 0: thin_high_score-like cell (c_320_81 values: S6=0, T1b=0, T1c=0, T2=0, P4=0)
    row_thin = {
        "cell_id": "thin_cell",
        "S1": 0.0,
        "S2": 1.0,
        "S3": 1.0,
        "S4": 1.0,
        "S5": 1.0,
        "S6": 0.0,
        "D1": 1.0,
        "D2": 1.0,
        "D3": 0.939,
        "P1": 1.0,
        "P2": 1.0,
        "P3": 0.326,
        "P4": 0.0,
        "T1a": 1.0,
        "T1b": 0.0,
        "T1c": 0.0,
        "T2": 0.0,
        "T3": 1.0,
    }
    # Row 1: fewer than 3 active families (only S6 and P3 > 0)
    row_sparse = {f: 0.0 for f in fams}
    row_sparse.update({"cell_id": "sparse_cell", "S6": 1.0, "P3": 0.5})
    # Row 2: all-zero cell
    row_zero = {f: 0.0 for f in fams}
    row_zero["cell_id"] = "zero_cell"

    features_df = pd.DataFrame([row_thin, row_sparse, row_zero])
    grid_df = pd.DataFrame(
        {
            "cell_id": ["thin_cell", "sparse_cell", "zero_cell"],
            "block_id": ["b_0_0", "b_0_0", "b_0_0"],
            "in_study_area": [True, True, True],
        }
    )
    coverage_df = pd.DataFrame(
        {
            "cell_id": ["thin_cell", "sparse_cell", "zero_cell"],
            "has_geology": [True, False, False],
            "has_geophysics": [False, False, False],
            "has_crustal": [True, True, False],
            "coverage_flag": [
                "geology_mapping|crustal_model",
                "crustal_model",
                "none",
            ],
        }
    )
    ga_posthoc = pd.DataFrame(
        {
            "cell_id": ["thin_cell", "sparse_cell", "zero_cell"],
            "ga_comprehensive_score": [0.0, 0.0, 0.0],
            "ga_consistent_score": [0.0, 0.0, 0.0],
        }
    )

    exp = build_explain_baseline(cfg, features_df, coverage_df, grid_df, ga_posthoc)
    eps = cfg.baseline_weights.eps
    fam_contrib_cols = [f"contrib_{f}" for f in fams]

    # (c) Identity ln(score/100) == ln(eps) + sum(family gains) within 1e-9
    expected_ln = np.log(exp["score"].to_numpy() / 100.0)
    np.testing.assert_allclose(
        np.log(eps) + exp[fam_contrib_cols].sum(axis=1).to_numpy(),
        expected_ln,
        atol=1e-9,
    )

    # (b) A family with value 0 never gets nonzero gain
    for i in range(len(exp)):
        for f in fams:
            if float(exp.iloc[i][f"fam_{f}"]) == 0.0:
                assert float(exp.iloc[i][f"contrib_{f}"]) == 0.0
                assert float(exp.iloc[i][f"lift_{f}"]) == 0.0

    # (a) Every returned baseline driver has family value > 0
    for i in range(len(exp)):
        drv_str = str(exp.iloc[i]["top_3_drivers"])
        for f in fams:
            if float(exp.iloc[i][f"fam_{f}"]) == 0.0:
                assert f"{f} (" not in drv_str

    # (d) Regression check on thin_high_score cell: silent families have 0 gain and are not drivers
    thin_row = exp.iloc[0]
    for silent_f in ("T1b", "T1c", "T2", "S6", "P4"):
        assert float(thin_row[f"lift_{silent_f}"]) == 0.0
        assert f"{silent_f} (" not in str(thin_row["top_3_drivers"])
    assert "T1b" in str(thin_row["limiting_factors"])
    assert "T2" in str(thin_row["limiting_factors"])

    # Sparse cell: fewer than 3 active drivers noted
    sparse_row = exp.iloc[1]
    assert "only 2 active families" in str(sparse_row["top_3_drivers"])


def test_png_palette_matches_legend_stops(tmp_path: pytest.TempPathFactory) -> None:
    from geomine.layers_render import LEGEND_TEXT, PALETTE_STOPS, _render_png
    from PIL import Image

    assert "Dark violet = low percentile" in LEGEND_TEXT
    assert "bright yellow = high percentile" in LEGEND_TEXT

    arr = np.array([[0.0, 0.25, 0.5, 0.75, 1.0], [np.nan, 0.125, 0.375, 0.625, 0.875]])
    out_png = tmp_path / "ramp.png"
    _render_png(arr, out_png)
    rgba = np.array(Image.open(out_png).convert("RGBA"))

    # NaN pixel is transparent; finite pixels have alpha 215
    assert rgba[1, 0, 3] == 0
    assert (rgba[0, :, 3] == 215).all()

    # Check rendered pixel RGB at [0, 0.25, 0.5, 0.75, 1.0] matches PALETTE_STOPS[::2]
    expected_hex = PALETTE_STOPS[::2]
    for col_idx, hx in enumerate(expected_hex):
        exp_rgb = tuple(int(hx[i : i + 2], 16) for i in (1, 3, 5))
        got_rgb = tuple(int(x) for x in rgba[0, col_idx, :3])
        assert all(abs(g - e) <= 2 for g, e in zip(got_rgb, exp_rgb, strict=True)), (
            f"stop {col_idx} ({hx}): got {got_rgb}, expected {exp_rgb}"
        )
