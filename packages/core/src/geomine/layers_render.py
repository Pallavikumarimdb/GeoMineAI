"""Render EPSG:4326 PNG map overlays, layers.json, and footprint.geojson (Phase 7.1)."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir())

import matplotlib

matplotlib.use("Agg")
import matplotlib.image
import numpy as np
import pandas as pd
from affine import Affine
from pyproj import Transformer
from rasterio.features import shapes
from rasterio.warp import Resampling, calculate_default_transform, reproject

from geomine.config import load_config

LEGEND_TEXT = "percentile within study area: a relative ranking, not a probability"

LAYER_SPECS: list[tuple[str, str, str]] = [
    (
        "baseline",
        "Baseline Prospectivity",
        "Weighted geometric mean of 4 mineral-system components",
    ),
    (
        "logreg",
        "Logistic Regression (no_high_risk)",
        "Spatial-CV logistic regression (14 families)",
    ),
    ("comp_source", "Component: Source", "Baseline Source component score"),
    ("comp_energy", "Component: Energy", "Baseline Energy component score"),
    ("comp_pathway", "Component: Pathway", "Baseline Pathway component score"),
    ("comp_deposition", "Component: Deposition", "Baseline Deposition component score"),
    ("ga_comprehensive", "GA Comprehensive (IOCG_Final)", "Geoscience Australia comprehensive map"),
    ("ga_consistent", "GA Consistent (IOCG_C)", "Geoscience Australia consistent-input map"),
]


def _percentile_grid(
    grid_df: pd.DataFrame,
    cell_scores: pd.Series,
    nrows: int,
    ncols: int,
) -> np.ndarray:
    """Compute within-study-area percentile rank [0, 1] placed into (nrows, ncols) with NaN."""
    valid_mask = grid_df["in_study_area"].to_numpy()
    s = grid_df["cell_id"].map(cell_scores).to_numpy(dtype=np.float64)
    pct = np.full(len(grid_df), np.nan, dtype=np.float32)

    valid_vals = s[valid_mask]
    finite = np.isfinite(valid_vals)
    if finite.any():
        ranks = pd.Series(valid_vals).rank(method="average", pct=True).to_numpy(dtype=np.float32)
        pct[valid_mask] = ranks
    return pct.reshape((nrows, ncols))


def _render_png(arr_4326: np.ndarray, out_png: Path) -> None:
    """Render a [0, 1] 2-D array (NaN -> transparent) to RGBA PNG."""
    cmap = matplotlib.colormaps["YlOrRd"]
    valid = np.isfinite(arr_4326)
    norm = np.where(valid, np.clip(arr_4326, 0.0, 1.0), 0.0)
    rgba = (cmap(norm) * 255).astype(np.uint8)
    rgba[~valid, 3] = 0
    rgba[valid, 3] = 215
    matplotlib.image.imsave(out_png, rgba)


def run_layers(profile: str | None = None) -> Path:
    """Render EPSG:4326 PNG overlays, layers.json, and footprint.geojson into artifacts/layers/."""
    cfg = load_config(profile=profile)
    assert cfg.paths.artifacts_dir is not None
    art_dir = cfg.paths.artifacts_dir

    grid_df = pd.read_parquet(art_dir / "grid.parquet")
    bl_df = pd.read_parquet(art_dir / "scores_baseline.parquet")
    lr_df = pd.read_parquet(art_dir / "scores_lr.parquet")
    ga_df = pd.read_parquet(art_dir / "ga_baseline.parquet")

    cell = cfg.grid.cell_size_m
    minx = float(grid_df["x_m"].min() - 0.5 * cell)
    maxy = float(grid_df["y_m"].max() + 0.5 * cell)
    nrows = int(grid_df["row"].max() + 1)
    ncols = int(grid_df["col"].max() + 1)
    src_transform = Affine.translation(minx, maxy) * Affine.scale(cell, -cell)

    maxx = minx + ncols * cell
    miny = maxy - nrows * cell
    dst_transform, dst_w, dst_h = calculate_default_transform(
        cfg.grid.crs_metric, "EPSG:4326", ncols, nrows, minx, miny, maxx, maxy
    )
    if dst_w > 1600:
        scale = 1600.0 / dst_w
        dst_w = 1600
        dst_h = max(1, int(round(dst_h * scale)))
        dst_transform = Affine.translation(dst_transform.c, dst_transform.f) * Affine.scale(
            (dst_transform.a * (ncols / dst_w)) if False else (maxx - minx) / dst_w,
        )
        # Recompute exact WGS84 bounds for 1600 px width
        t_ll = Transformer.from_crs(cfg.grid.crs_metric, "EPSG:4326", always_xy=True)
        cx, cy = t_ll.transform([minx, maxx, minx, maxx], [miny, miny, maxy, maxy])
        w_lon, e_lon = min(cx), max(cx)
        s_lat, n_lat = min(cy), max(cy)
        dst_transform = Affine.translation(w_lon, n_lat) * Affine.scale(
            (e_lon - w_lon) / dst_w, -(n_lat - s_lat) / dst_h
        )

    west, north = dst_transform * (0, 0)
    east, south = dst_transform * (dst_w, dst_h)
    bounds = [[round(south, 6), round(west, 6)], [round(north, 6), round(east, 6)]]

    series_map: dict[str, pd.Series] = {
        "baseline": bl_df.set_index("cell_id")["baseline_score"],
        "logreg": lr_df.set_index("cell_id")["score_no_high_risk"],
        "comp_source": bl_df.set_index("cell_id")["comp_source"],
        "comp_energy": bl_df.set_index("cell_id")["comp_energy"],
        "comp_pathway": bl_df.set_index("cell_id")["comp_pathway"],
        "comp_deposition": bl_df.set_index("cell_id")["comp_deposition"],
        "ga_comprehensive": ga_df.set_index("cell_id")["IOCG_Final"],
        "ga_consistent": ga_df.set_index("cell_id")["IOCG_C"],
    }

    layers_dir = art_dir / "layers"
    layers_dir.mkdir(parents=True, exist_ok=True)
    meta_entries: list[dict[str, Any]] = []

    for name, title, desc in LAYER_SPECS:
        src_arr = _percentile_grid(grid_df, series_map[name], nrows, ncols)
        dst_arr = np.full((dst_h, dst_w), np.nan, dtype=np.float32)
        reproject(
            source=src_arr,
            destination=dst_arr,
            src_transform=src_transform,
            src_crs=cfg.grid.crs_metric,
            dst_transform=dst_transform,
            dst_crs="EPSG:4326",
            resampling=Resampling.bilinear,
            src_nodata=np.nan,
            dst_nodata=np.nan,
        )
        png_path = layers_dir / f"{name}.png"
        _render_png(dst_arr, png_path)
        meta_entries.append(
            {
                "name": name,
                "title": title,
                "description": desc,
                "bounds": bounds,
                "legend": LEGEND_TEXT,
                "width": dst_w,
                "height": dst_h,
            }
        )
        print(f"[layers] Wrote {png_path} ({dst_w}x{dst_h})")

    layers_json = layers_dir / "layers.json"
    layers_json.write_text(json.dumps(meta_entries, indent=2), encoding="utf-8")

    # Footprint boundary GeoJSON in EPSG:4326
    mask_3577 = grid_df["in_study_area"].to_numpy(dtype=np.uint8).reshape((nrows, ncols))
    mask_4326 = np.zeros((dst_h, dst_w), dtype=np.uint8)
    reproject(
        source=mask_3577,
        destination=mask_4326,
        src_transform=src_transform,
        src_crs=cfg.grid.crs_metric,
        dst_transform=dst_transform,
        dst_crs="EPSG:4326",
        resampling=Resampling.nearest,
        src_nodata=0,
        dst_nodata=0,
    )
    feats = [
        {"type": "Feature", "properties": {"name": "study_area_footprint"}, "geometry": geom}
        for geom, val in shapes(mask_4326, mask=(mask_4326 == 1), transform=dst_transform)
        if val == 1
    ]
    geojson = {"type": "FeatureCollection", "features": feats}
    fp_path = layers_dir / "footprint.geojson"
    fp_path.write_text(json.dumps(geojson), encoding="utf-8")
    print(f"[layers] Wrote {layers_json} and {fp_path}")
    return layers_json
