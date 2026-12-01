"""Generate minimal synthetic artifacts for CI E2E tests (no raw data needed)."""

from __future__ import annotations

import argparse
import json
import struct
import zlib
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from geomine.features.registry import COMPONENT_FAMILIES, FAMILY_REGISTRY
from pyproj import Transformer


def _solid_rgba_png(width: int, height: int, rgba: tuple[int, int, int, int]) -> bytes:
    """Encode a minimal solid-colour RGBA PNG without Pillow."""
    raw_row = b"\x00" + bytes(rgba) * width
    raw = raw_row * height

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def build_ci_artifacts(art_dir: Path) -> None:
    """Create synthetic artifacts covering the study bbox with 28 deposits."""
    art_dir.mkdir(parents=True, exist_ok=True)
    layers_dir = art_dir / "layers"
    layers_dir.mkdir(parents=True, exist_ok=True)

    nrows, ncols = 25, 25
    lons = np.linspace(132.80, 141.50, ncols)
    lats = np.linspace(-14.20, -21.68, nrows)
    lon_grid, lat_grid = np.meshgrid(lons, lats)
    lon = lon_grid.ravel()
    lat = lat_grid.ravel()
    r_flat = np.repeat(np.arange(nrows), ncols)
    c_flat = np.tile(np.arange(ncols), nrows)

    t_m = Transformer.from_crs("EPSG:4326", "EPSG:3577", always_xy=True)
    x_m, y_m = t_m.transform(lon, lat)
    cell_ids = [f"c_{r}_{c}" for r, c in zip(r_flat, c_flat, strict=False)]
    n = len(cell_ids)

    pd.DataFrame(
        {
            "cell_id": cell_ids,
            "row": r_flat,
            "col": c_flat,
            "x_m": x_m,
            "y_m": y_m,
            "lon": lon,
            "lat": lat,
            "area_m2": np.full(n, 2000.0 * 2000.0),
            "block_id": [f"b_{r // 8}_{c // 8}" for r, c in zip(r_flat, c_flat, strict=False)],
            "footprint_coverage": np.ones(n),
            "in_study_area": np.ones(n, dtype=bool),
        }
    ).to_parquet(art_dir / "grid.parquet", index=False)

    # 28 synthetic deposits (including Ernest Henry and Warrego)
    dep_rows: list[dict[str, Any]] = [
        {
            "Deposit": "Ernest Henry",
            "Principal deposit type": "Ernest Henry-type copper-gold",
            "District": "Cloncurry",
            "Latitude": -20.4408,
            "Longitude": 140.7089,
        },
        {
            "Deposit": "Warrego",
            "Principal deposit type": "Tennant Creek-type copper-gold",
            "District": "Tennant Creek",
            "Latitude": -19.4628,
            "Longitude": 133.8350,
        },
    ]
    for i in range(26):
        is_tc = i < 12
        dep_rows.append(
            {
                "Deposit": f"Synthetic Deposit {i + 1}",
                "Principal deposit type": (
                    "Tennant Creek-type copper-gold" if is_tc else "Ernest Henry-type copper-gold"
                ),
                "District": "Tennant Creek" if is_tc else "Cloncurry",
                "Latitude": (-19.65 + (i % 4) * 0.08) if is_tc else (-20.70 + (i % 4) * 0.08),
                "Longitude": (134.19 + (i // 4) * 0.08) if is_tc else (140.50 + (i // 4) * 0.08),
            }
        )
    pd.DataFrame(dep_rows).to_parquet(art_dir / "deposits.parquet", index=False)

    pos_set = {"c_5_5", "c_12_12", "c_20_20"}
    pd.DataFrame(
        {
            "cell_id": cell_ids,
            "label": [1 if cid in pos_set else 0 for cid in cell_ids],
            "n_deposits": [1 if cid in pos_set else 0 for cid in cell_ids],
        }
    ).to_parquet(art_dir / "labels.parquet", index=False)

    pd.DataFrame(
        {
            "cell_id": cell_ids,
            "has_geology": np.ones(n, dtype=bool),
            "has_geophysics": np.ones(n, dtype=bool),
            "has_crustal": np.ones(n, dtype=bool),
            "n_missing_families": np.zeros(n, dtype=np.int64),
            "coverage_flag": ["geology_mapping|geophysics|crustal_model"] * n,
        }
    ).to_parquet(art_dir / "coverage.parquet", index=False)

    rng = np.random.default_rng(42)
    comp_vals = {c: rng.uniform(0.2, 0.9, size=n) for c in COMPONENT_FAMILIES}
    ln_contribs = {c: 0.25 * np.log(comp_vals[c]) for c in COMPONENT_FAMILIES}
    bl_score = 100.0 * np.exp(sum(ln_contribs.values()))
    pd.DataFrame(
        {
            "cell_id": cell_ids,
            "baseline_score": bl_score,
            **{f"comp_{c}": comp_vals[c] for c in COMPONENT_FAMILIES},
        }
    ).to_parquet(art_dir / "scores_baseline.parquet", index=False)

    exp_bl: dict[str, Any] = {
        "cell_id": cell_ids,
        "score": bl_score,
        "percentile": pd.Series(bl_score).rank(pct=True).to_numpy() * 100.0,
        "floor_log_term": np.full(n, float(np.log(0.05)), dtype=np.float64),
        **{f"comp_{c}": comp_vals[c] for c in COMPONENT_FAMILIES},
        **{f"ln_contrib_{c}": ln_contribs[c] for c in COMPONENT_FAMILIES},
    }
    floor_k = 0.25 * float(np.log(0.05))
    for c, fams in COMPONENT_FAMILIES.items():
        gain_k = np.maximum(ln_contribs[c] - floor_k, 0.0)
        share = gain_k / len(fams)
        for f in fams:
            exp_bl[f"fam_{f}"] = comp_vals[c]
            exp_bl[f"contrib_{f}"] = share
            exp_bl[f"lift_{f}"] = share
    exp_bl["top_3_drivers"] = ["S1 (Evaporite-bearing rocks, +0.010)"] * n
    exp_bl["limiting_factors"] = ["P1 (Mapped faults, -0.010)"] * n
    exp_bl["coverage_flag"] = ["geology_mapping|geophysics|crustal_model"] * n
    exp_bl["confidence"] = ["high"] * n
    exp_bl["ga_comprehensive_score"] = rng.uniform(0.1, 0.9, size=n)
    exp_bl["ga_consistent_score"] = rng.uniform(0.1, 0.9, size=n)
    pd.DataFrame(exp_bl).to_parquet(art_dir / "explain_baseline.parquet", index=False)

    lr_fams = [s.family for s in FAMILY_REGISTRY if s.leakage_risk != "high"]
    lr_contribs = {f: rng.normal(0.0, 0.2, size=n) for f in lr_fams}
    logits = sum(lr_contribs.values()) - 0.5
    lr_probs = 1.0 / (1.0 + np.exp(-logits))
    pd.DataFrame({"cell_id": cell_ids, "score_no_high_risk": lr_probs}).to_parquet(
        art_dir / "scores_lr.parquet", index=False
    )
    exp_lr: dict[str, Any] = {
        "cell_id": cell_ids,
        "ablation": ["no_high_risk"] * n,
        "score": lr_probs,
        "logit": logits,
        "intercept": np.full(n, -0.5),
        "percentile": pd.Series(lr_probs).rank(pct=True).to_numpy() * 100.0,
        **{f"comp_{c}": comp_vals[c] for c in COMPONENT_FAMILIES},
    }
    for f in lr_fams:
        exp_lr[f"contrib_{f}"] = lr_contribs[f]
        exp_lr[f"lift_{f}"] = lr_contribs[f] - np.median(lr_contribs[f])
    exp_lr["top_3_drivers"] = ["P2 (+0.100)"] * n
    exp_lr["limiting_factors"] = ["P1 (-0.100)"] * n
    exp_lr["coverage_flag"] = ["geology_mapping|geophysics|crustal_model"] * n
    exp_lr["confidence"] = ["high"] * n
    exp_lr["ga_comprehensive_score"] = rng.uniform(0.1, 0.9, size=n)
    exp_lr["ga_consistent_score"] = rng.uniform(0.1, 0.9, size=n)
    pd.DataFrame(exp_lr).to_parquet(art_dir / "explain_logreg.parquet", index=False)

    pd.DataFrame(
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
    ).to_parquet(art_dir / "ga_baseline.parquet", index=False)

    (layers_dir / "baseline.png").write_bytes(_solid_rgba_png(16, 16, (220, 60, 40, 255)))
    bounds = [[float(lat.min()), float(lon.min())], [float(lat.max()), float(lon.max())]]
    (layers_dir / "layers.json").write_text(
        json.dumps(
            [
                {
                    "name": "baseline",
                    "title": "Baseline Prospectivity",
                    "description": "Synthetic CI fixture",
                    "bounds": bounds,
                    "legend": "percentile within study area: a relative ranking, not a probability",
                    "width": 16,
                    "height": 16,
                }
            ]
        ),
        encoding="utf-8",
    )
    (layers_dir / "footprint.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8"
    )

    val_models = [
        {
            "model": "baseline",
            "auc": 0.898,
            "auc_block_ci": [0.79, 0.96],
            "capture_10": 0.8,
            "capture_10_block_ci": [0.6, 0.95],
        },
        {
            "model": "ga_comprehensive",
            "auc": 0.875,
            "auc_block_ci": [0.75, 0.95],
            "capture_10": 0.6,
            "capture_10_block_ci": [0.4, 0.8],
        },
    ]
    lodo_transfers = [
        {
            "model": "baseline",
            "transfer": "Tennant Creek -> Cloncurry",
            "auc": 0.86,
            "auc_block_ci": [0.72, 0.95],
            "capture_10": 0.75,
            "capture_10_block_ci": [0.5, 0.9],
        }
    ]
    meta = {
        "profile": "synthetic",
        "cell_size_m": 50000,
        "block_size_m": 100000,
        "crs_metric": "EPSG:3577",
        "crs_source": "EPSG:4283",
        "grid": {
            "crs": "EPSG:3577",
            "cell_size_m": 50000,
            "rows": nrows,
            "cols": ncols,
            "n_valid_cells": n,
            "bounds_wgs84": bounds,
        },
        "config_hash": "synthetic-ci",
        "generated_at_utc": "2026-11-29T00:00:00+00:00",
        "counts": {"total_cells": n, "valid_cells": n, "spatial_blocks": 8, "positive_cells": 25},
        "models": [
            {"id": "baseline", "version": "1.0.0", "role": "primary"},
            {"id": "logreg", "version": "1.0.0", "role": "comparator"},
        ],
        "validation": {
            "headline": {
                "primary_model": "baseline",
                "scheme": "Pooled 100 km spatial block CV",
                "n_deposits": 25,
                "n_blocks": 8,
                "auc": 0.898,
                "auc_block_ci": [0.79, 0.96],
                "capture_10": 0.8,
                "caveat": "Indicative only; 95% block CIs overlap.",
            },
            "pooled": {"n_deposits": 25, "n_blocks": 8, "models": val_models},
            "buffered_50km": {
                "buffer_km": 50,
                "n_deposits": 25,
                "n_blocks": 8,
                "models": val_models,
            },
            "lodo": {
                "indicative_note": "Indicative only (2 districts).",
                "transfers": lodo_transfers,
            },
        },
        "limitations": ["Synthetic CI fixture."],
        "licence": "CC BY 4.0",
    }
    (art_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build synthetic artifacts for CI E2E.")
    parser.add_argument("--out", type=Path, default=Path("ci_artifacts"))
    args = parser.parse_args()
    build_ci_artifacts(args.out)


if __name__ == "__main__":
    main()
