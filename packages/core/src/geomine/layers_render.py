"""Render EPSG:3857 (Web Mercator) PNG map overlays, layers.json, and footprint.geojson."""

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
from matplotlib.colors import LinearSegmentedColormap
from pyproj import Transformer
from rasterio.features import shapes
from rasterio.warp import Resampling, calculate_default_transform, reproject

from geomine.config import load_config

# Single source of truth for the colour-blind-safe sequential palette (Viridis-like).
# Low end (#440154, dark violet) = Percentile 0; High end (#fde725, bright yellow) = Percentile 100.
PALETTE_STOPS: list[str] = [
    "#440154",
    "#482878",
    "#3e4989",
    "#31688e",
    "#26828e",
    "#1f9e89",
    "#35b779",
    "#6ece58",
    "#fde725",
]
VIRIDIS_CMAP = LinearSegmentedColormap.from_list("geomine_viridis", PALETTE_STOPS, N=256)

LEGEND_TEXT = (
    "Dark violet = low percentile; bright yellow = high percentile. "
    "Percentile within study area: a relative ranking, not a probability."
)

LAYER_SPECS: list[tuple[str, str, str]] = [
    ("baseline", "Baseline Prospectivity", "Weighted geometric mean of 4 components"),
    ("logreg", "Logistic Regression (no_high_risk)", "Spatial-CV LR (14 families)"),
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


def _render_png(arr_3857: np.ndarray, out_png: Path) -> None:
    """Render a [0, 1] 2-D array (NaN -> transparent) to RGBA PNG using VIRIDIS_CMAP."""
    valid = np.isfinite(arr_3857)
    norm = np.where(valid, np.clip(arr_3857, 0.0, 1.0), 0.0)
    rgba = (VIRIDIS_CMAP(norm) * 255).astype(np.uint8)
    rgba[~valid, 3] = 0
    rgba[valid, 3] = 215
    matplotlib.image.imsave(out_png, rgba)


def run_layers(profile: str | None = None) -> Path:
    """Render EPSG:3857 PNG overlays, layers.json (lat/lon bounds), and footprint.geojson."""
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

    # Render in Web Mercator (EPSG:3857) so Leaflet imageOverlay aligns without ~4 km shift
    dst_transform, dst_w, dst_h = calculate_default_transform(
        cfg.grid.crs_metric, "EPSG:3857", ncols, nrows, minx, miny, maxx, maxy
    )
    if dst_w > 1600:
        scale = 1600.0 / dst_w
        dst_w = 1600
        dst_h = max(1, int(round(dst_h * scale)))
        west_m, north_m = dst_transform * (0, 0)
        east_m, south_m = dst_transform * (
            int(round(dst_w / scale)),
            int(round(dst_h / scale)),
        )
        dst_transform = Affine.translation(west_m, north_m) * Affine.scale(
            (east_m - west_m) / dst_w, -(north_m - south_m) / dst_h
        )

    west_m, north_m = dst_transform * (0, 0)
    east_m, south_m = dst_transform * (dst_w, dst_h)
    t_to_4326 = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)
    west_lon, south_lat = t_to_4326.transform(west_m, south_m)
    east_lon, north_lat = t_to_4326.transform(east_m, north_m)
    bounds = [
        [round(float(south_lat), 6), round(float(west_lon), 6)],
        [round(float(north_lat), 6), round(float(east_lon), 6)],
    ]
    bounds_3857 = [
        [round(float(south_m), 2), round(float(west_m), 2)],
        [round(float(north_m), 2), round(float(east_m), 2)],
    ]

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
            dst_crs="EPSG:3857",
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
                "crs": "EPSG:3857",
                "bounds": bounds,
                "bounds_3857": bounds_3857,
                "legend": LEGEND_TEXT,
                "palette": PALETTE_STOPS,
                "width": dst_w,
                "height": dst_h,
            }
        )
        print(f"[layers] Wrote {png_path} ({dst_w}x{dst_h}, EPSG:3857)")

    layers_json = layers_dir / "layers.json"
    layers_json.write_text(json.dumps(meta_entries, indent=2), encoding="utf-8")

    # Footprint boundary GeoJSON in EPSG:4326
    t_4326, w_4326, h_4326 = calculate_default_transform(
        cfg.grid.crs_metric, "EPSG:4326", ncols, nrows, minx, miny, maxx, maxy
    )
    mask_3577 = grid_df["in_study_area"].to_numpy(dtype=np.uint8).reshape((nrows, ncols))
    mask_4326 = np.zeros((h_4326, w_4326), dtype=np.uint8)
    reproject(
        source=mask_3577,
        destination=mask_4326,
        src_transform=src_transform,
        src_crs=cfg.grid.crs_metric,
        dst_transform=t_4326,
        dst_crs="EPSG:4326",
        resampling=Resampling.nearest,
        src_nodata=0,
        dst_nodata=0,
    )
    feats = [
        {"type": "Feature", "properties": {"name": "study_area_footprint"}, "geometry": geom}
        for geom, val in shapes(mask_4326, mask=(mask_4326 == 1), transform=t_4326)
        if val == 1
    ]
    geojson = {"type": "FeatureCollection", "features": feats}
    fp_path = layers_dir / "footprint.geojson"
    fp_path.write_text(json.dumps(geojson), encoding="utf-8")
    print(f"[layers] Wrote {layers_json} and {fp_path}")
    return layers_json
