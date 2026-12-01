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
from geomine.layers_render import LEGEND_TEXT, PALETTE_STOPS, VIRIDIS_CMAP
from pyproj import Transformer


def _rgba_array_png(rgba: np.ndarray) -> bytes:
    """Encode an (H, W, 4) uint8 RGBA array as PNG without Pillow."""
    height, width, _ = rgba.shape
    raw = b"".join(b"\x00" + rgba[y].tobytes() for y in range(height))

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

    south, west = float(lat.min()), float(lon.min())
    north, east = float(lat.max()), float(lon.max())
    bounds = [[south, west], [north, east]]

    png_w, png_h = 128, 128
    px_lons = np.linspace(west, east, png_w)
    y_min = float(np.log(np.tan(np.pi / 4.0 + np.radians(south) / 2.0)))
    y_max = float(np.log(np.tan(np.pi / 4.0 + np.radians(north) / 2.0)))
    py_merc = np.linspace(y_max, y_min, png_h)
    px_lats = np.degrees(2.0 * np.arctan(np.exp(py_merc)) - np.pi / 2.0)
    lon_img, lat_img = np.meshgrid(px_lons, px_lats)
    qx_m, qy_m = t_m.transform(lon_img.ravel(), lat_img.ravel())
    cell_size_m = 50000.0
    minx = float(x_m.min() - 0.5 * cell_size_m)
    maxy = float(y_m.max() + 0.5 * cell_size_m)
    px_cols = np.floor((qx_m - minx) / cell_size_m).astype(np.int64)
    px_rows = np.floor((maxy - qy_m) / cell_size_m).astype(np.int64)
    in_bounds = (px_rows >= 0) & (px_rows < nrows) & (px_cols >= 0) & (px_cols < ncols)
    safe_rows = np.clip(px_rows, 0, nrows - 1)
    safe_cols = np.clip(px_cols, 0, ncols - 1)
    pct_vals = exp_bl["percentile"][safe_rows * ncols + safe_cols] / 100.0
    rgba_float = VIRIDIS_CMAP(np.clip(pct_vals.reshape(png_h, png_w), 0.0, 1.0))
    rgba_uint8 = np.empty((png_h, png_w, 4), dtype=np.uint8)
    rgba_uint8[..., :3] = np.clip(np.round(rgba_float[..., :3] * 255.0), 0, 255).astype(np.uint8)
    rgba_uint8[..., 3] = np.where(in_bounds.reshape(png_h, png_w), 215, 0)
    (layers_dir / "baseline.png").write_bytes(_rgba_array_png(rgba_uint8))

    (layers_dir / "layers.json").write_text(
        json.dumps(
            [
                {
                    "name": "baseline",
                    "title": "Baseline Prospectivity",
                    "description": "Synthetic CI fixture",
                    "bounds": bounds,
                    "legend": LEGEND_TEXT,
                    "palette": PALETTE_STOPS,
                    "width": png_w,
                    "height": png_h,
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
