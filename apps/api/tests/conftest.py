"""Synthetic 30x30 artifact fixture for CI-safe FastAPI tests."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from geomine.features.registry import COMPONENT_FAMILIES, FAMILY_REGISTRY
from geomine_api.main import create_app
from geomine_api.settings import APISettings
from pyproj import Transformer


def build_synthetic_artifacts(art_dir: Path, cfg_dir: Path) -> None:
    """Create a minimal valid 30x30 artifact set in ``art_dir``."""
    art_dir.mkdir(parents=True, exist_ok=True)
    layers_dir = art_dir / "layers"
    layers_dir.mkdir(parents=True, exist_ok=True)
    cfg_dir.mkdir(parents=True, exist_ok=True)

    nrows, ncols = 30, 30
    cell = 5000.0
    minx, maxy = 100000.0, -2100000.0
    t_ll = Transformer.from_crs("EPSG:3577", "EPSG:4326", always_xy=True)

    rows_idx, cols_idx = np.meshgrid(np.arange(nrows), np.arange(ncols), indexing="ij")
    r_flat = rows_idx.ravel()
    c_flat = cols_idx.ravel()
    x_m = minx + (c_flat + 0.5) * cell
    y_m = maxy - (r_flat + 0.5) * cell
    lon, lat = t_ll.transform(x_m, y_m)

    # Leave outer border + interior cell (10, 10) invalid so we can test 404 inside bbox
    in_study = (r_flat > 0) & (c_flat > 0) & ~((r_flat == 10) & (c_flat == 10))
    cell_ids = [f"c_{r}_{c}" for r, c in zip(r_flat, c_flat, strict=False)]

    grid_df = pd.DataFrame(
        {
            "cell_id": cell_ids,
            "row": r_flat,
            "col": c_flat,
            "x_m": x_m,
            "y_m": y_m,
            "lon": lon,
            "lat": lat,
            "area_m2": np.full(len(cell_ids), cell * cell),
            "block_id": [f"b_{r // 10}_{c // 10}" for r, c in zip(r_flat, c_flat, strict=False)],
            "footprint_coverage": np.where(in_study, 1.0, 0.0),
            "in_study_area": in_study,
        }
    )
    grid_df.to_parquet(art_dir / "grid.parquet", index=False)

    # 3 positive deposits
    pos_set = {"c_5_5", "c_15_15", "c_25_25"}
    labels_df = pd.DataFrame(
        {
            "cell_id": cell_ids,
            "label": [1 if cid in pos_set else 0 for cid in cell_ids],
            "n_deposits": [1 if cid in pos_set else 0 for cid in cell_ids],
        }
    )
    labels_df.to_parquet(art_dir / "labels.parquet", index=False)

    rng = np.random.default_rng(123)
    n = len(cell_ids)
    has_geo = np.ones(n, dtype=bool)
    has_geo[100] = False
    cov_df = pd.DataFrame(
        {
            "cell_id": cell_ids,
            "has_geology": has_geo,
            "has_geophysics": np.ones(n, dtype=bool),
            "has_crustal": np.ones(n, dtype=bool),
            "n_missing_families": np.zeros(n, dtype=np.int64),
            "coverage_flag": ["geology_mapping|geophysics|crustal_model"] * n,
        }
    )
    cov_df.to_parquet(art_dir / "coverage.parquet", index=False)

    # Baseline scores & exact log-space decomposition
    comp_vals = {c: rng.uniform(0.05, 0.9, size=n) for c in COMPONENT_FAMILIES}
    ln_contribs = {c: 0.25 * np.log(comp_vals[c]) for c in COMPONENT_FAMILIES}
    bl_score = 100.0 * np.exp(sum(ln_contribs.values()))
    bl_score[~in_study] = np.nan

    scores_bl = pd.DataFrame(
        {
            "cell_id": cell_ids,
            "baseline_score": bl_score,
            **{f"comp_{c}": comp_vals[c] for c in COMPONENT_FAMILIES},
        }
    )
    scores_bl.to_parquet(art_dir / "scores_baseline.parquet", index=False)

    valid_ids = [cid for cid, ok in zip(cell_ids, in_study, strict=False) if ok]
    n_v = len(valid_ids)
    bl_v = bl_score[in_study]
    exp_bl_dict: dict[str, object] = {
        "cell_id": valid_ids,
        "score": bl_v,
        "percentile": pd.Series(bl_v).rank(pct=True).to_numpy() * 100.0,
        "floor_log_term": np.full(n_v, float(np.log(0.05)), dtype=np.float64),
        **{f"comp_{c}": comp_vals[c][in_study] for c in COMPONENT_FAMILIES},
        **{f"ln_contrib_{c}": ln_contribs[c][in_study] for c in COMPONENT_FAMILIES},
    }
    floor_k = 0.25 * float(np.log(0.05))
    for c, fams in COMPONENT_FAMILIES.items():
        gain_k = np.maximum(ln_contribs[c][in_study] - floor_k, 0.0)
        share = gain_k / len(fams)
        for f in fams:
            exp_bl_dict[f"fam_{f}"] = comp_vals[c][in_study]
            exp_bl_dict[f"contrib_{f}"] = share
            exp_bl_dict[f"lift_{f}"] = share
    exp_bl_dict["top_3_drivers"] = ["S1 (Evaporite-bearing rocks, +0.010)"] * n_v
    exp_bl_dict["limiting_factors"] = ["P1 (Mapped faults, -0.010)"] * n_v
    exp_bl_dict["coverage_flag"] = ["geology_mapping|geophysics|crustal_model"] * n_v
    exp_bl_dict["confidence"] = ["high"] * n_v
    exp_bl_dict["ga_comprehensive_score"] = rng.uniform(0.1, 0.9, size=n_v)
    exp_bl_dict["ga_consistent_score"] = rng.uniform(0.1, 0.9, size=n_v)
    pd.DataFrame(exp_bl_dict).to_parquet(art_dir / "explain_baseline.parquet", index=False)

    # LR scores & explain
    lr_fams = [s.family for s in FAMILY_REGISTRY if s.leakage_risk != "high"]
    lr_contribs = {f: rng.normal(0.0, 0.2, size=n_v) for f in lr_fams}
    intercept = -0.5
    logits = sum(lr_contribs.values()) + intercept
    lr_probs = 1.0 / (1.0 + np.exp(-logits))
    pd.DataFrame({"cell_id": valid_ids, "score_no_high_risk": lr_probs}).to_parquet(
        art_dir / "scores_lr.parquet", index=False
    )
    exp_lr_dict: dict[str, object] = {
        "cell_id": valid_ids,
        "ablation": ["no_high_risk"] * n_v,
        "score": lr_probs,
        "logit": logits,
        "intercept": np.full(n_v, intercept),
        "percentile": pd.Series(lr_probs).rank(pct=True).to_numpy() * 100.0,
        **{f"comp_{c}": comp_vals[c][in_study] for c in COMPONENT_FAMILIES},
    }
    for f in lr_fams:
        exp_lr_dict[f"contrib_{f}"] = lr_contribs[f]
        exp_lr_dict[f"lift_{f}"] = lr_contribs[f] - np.median(lr_contribs[f])
    exp_lr_dict["top_3_drivers"] = ["P2 (+0.100)"] * n_v
    exp_lr_dict["limiting_factors"] = ["P1 (-0.100)"] * n_v
    exp_lr_dict["coverage_flag"] = ["geology_mapping|geophysics|crustal_model"] * n_v
    exp_lr_dict["confidence"] = ["high"] * n_v
    exp_lr_dict["ga_comprehensive_score"] = rng.uniform(0.1, 0.9, size=n_v)
    exp_lr_dict["ga_consistent_score"] = rng.uniform(0.1, 0.9, size=n_v)
    pd.DataFrame(exp_lr_dict).to_parquet(art_dir / "explain_logreg.parquet", index=False)

    # GA baseline
    ga_df = pd.DataFrame(
        {
            "cell_id": cell_ids,
            "IOCG_Final": rng.uniform(0.1, 0.9, size=n),
            "IOCG_C": rng.uniform(0.1, 0.9, size=n),
            "IOCG_Final_S_norm": rng.uniform(0.1, 0.9, size=n),
            "IOCG_Final_D_norm": rng.uniform(0.1, 0.9, size=n),
            "IOCG_Final_P_norm": rng.uniform(0.1, 0.9, size=n),
            "IOCG_Final_T_norm": rng.uniform(0.1, 0.9, size=n),
            "IOCG_C_S_norm": rng.uniform(0.1, 0.9, size=n),
            "IOCG_C_D_norm": rng.uniform(0.1, 0.9, size=n),
            "IOCG_C_P_norm": rng.uniform(0.1, 0.9, size=n),
            "IOCG_C_T_norm": rng.uniform(0.1, 0.9, size=n),
        }
    )
    ga_df.to_parquet(art_dir / "ga_baseline.parquet", index=False)

    # Tiny valid 1x1 PNG + layers.json + footprint.geojson
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00"
        b"\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    (layers_dir / "baseline.png").write_bytes(png_bytes)
    bounds = [
        [float(lat[in_study].min()), float(lon[in_study].min())],
        [float(lat[in_study].max()), float(lon[in_study].max())],
    ]
    (layers_dir / "layers.json").write_text(
        json.dumps(
            [
                {
                    "name": "baseline",
                    "title": "Baseline",
                    "description": "Synthetic",
                    "bounds": bounds,
                    "legend": "percentile within study area: a relative ranking, not a probability",
                    "width": 1,
                    "height": 1,
                }
            ]
        ),
        encoding="utf-8",
    )
    (layers_dir / "footprint.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8"
    )
    (cfg_dir / "places.yaml").write_text(
        "places:\n  - name: TestTown\n    lat: -20.0\n    lon: 135.0\n    note: approx\n",
        encoding="utf-8",
    )

    meta = {
        "profile": "synthetic",
        "cell_size_m": 5000,
        "block_size_m": 50000,
        "crs_metric": "EPSG:3577",
        "crs_source": "EPSG:4283",
        "grid": {
            "crs": "EPSG:3577",
            "cell_size_m": 5000,
            "rows": nrows,
            "cols": ncols,
            "n_valid_cells": n_v,
            "bounds_wgs84": bounds,
        },
        "config_hash": "synthetic1234",
        "generated_at_utc": "2026-11-28T00:00:00+00:00",
        "counts": {"total_cells": n, "valid_cells": n_v, "spatial_blocks": 9, "positive_cells": 3},
        "models": [
            {"id": "baseline", "version": "1.0.0", "role": "primary"},
            {"id": "logreg", "version": "1.0.0", "role": "comparator"},
        ],
        "validation": {"pooled": {"n_deposits": 3, "n_blocks": 3, "models": []}},
        "limitations": ["Synthetic test fixture."],
        "licence": "CC BY 4.0",
    }
    (art_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


@pytest.fixture()
def synthetic_client(tmp_path: Path) -> TestClient:
    art_dir = tmp_path / "artifacts"
    cfg_dir = tmp_path / "config"
    build_synthetic_artifacts(art_dir, cfg_dir)
    app = create_app(APISettings(artifacts_dir=art_dir, config_dir=cfg_dir, data_dir=tmp_path))
    with TestClient(app) as client:
        yield client
