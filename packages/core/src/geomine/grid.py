"""Regular metric grid construction in EPSG:3577 from Blank_raster footprint."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from affine import Affine
from pyproj import Transformer
from rasterio.warp import Resampling, calculate_default_transform, reproject

from geomine.cache import compute_step_key, is_step_cached, write_step_cache
from geomine.checks import assert_no_extreme_values
from geomine.config import GeoMineConfig, load_config
from geomine.contracts import GridSchema
from geomine.io.download import find_all_gdb_paths


def find_input_gdb(raw_dir: Path) -> Path:
    """Locate `IOCG_Input_Data.gdb` under `raw_dir`."""
    for p in find_all_gdb_paths(raw_dir):
        if p.name == "IOCG_Input_Data.gdb":
            return p
    raise FileNotFoundError(f"IOCG_Input_Data.gdb not found in {raw_dir}")


def check_study_area_matches_raster(cfg: GeoMineConfig, gdb_path: Path) -> None:
    """Verify config study_area matches Blank_raster extent within max_deviation_deg."""
    with rasterio.open(f"OpenFileGDB:{gdb_path}:Blank_raster") as src:
        b = src.bounds
    sa = cfg.grid.study_area
    diffs = [
        abs(sa.lon_min - b.left),
        abs(sa.lon_max - b.right),
        abs(sa.lat_min - b.bottom),
        abs(sa.lat_max - b.top),
    ]
    if max(diffs) > cfg.grid.max_deviation_deg:
        raise ValueError(
            f"Config study_area deviates from Blank_raster by {max(diffs):.4f} deg "
            f"(> {cfg.grid.max_deviation_deg} deg)."
        )


def build_grid_dataframe(cfg: GeoMineConfig, gdb_path: Path) -> pd.DataFrame:
    """Build snapped EPSG:3577 grid and reproject Blank_raster for valid study-area mask."""
    cell = cfg.grid.cell_size_m
    block = cfg.grid.block_size_m
    crs_metric = cfg.grid.crs_metric

    with rasterio.open(f"OpenFileGDB:{gdb_path}:Blank_raster") as src:
        _, width, height = calculate_default_transform(
            src.crs, crs_metric, src.width, src.height, *src.bounds
        )
        # Recompute exact projected bounds from all 4 corners
        t_to_m = Transformer.from_crs(src.crs, crs_metric, always_xy=True)
        corners_x, corners_y = t_to_m.transform(
            [src.bounds.left, src.bounds.right, src.bounds.left, src.bounds.right],
            [src.bounds.bottom, src.bounds.bottom, src.bounds.top, src.bounds.top],
        )
        minx = math.floor(min(corners_x) / cell) * cell
        maxx = math.ceil(max(corners_x) / cell) * cell
        miny = math.floor(min(corners_y) / cell) * cell
        maxy = math.ceil(max(corners_y) / cell) * cell

        ncols = int(round((maxx - minx) / cell))
        nrows = int(round((maxy - miny) / cell))
        dst_transform = Affine.translation(minx, maxy) * Affine.scale(cell, -cell)

        blank_src = src.read(1).astype(np.float32)
        dst_cov = np.zeros((nrows, ncols), dtype=np.float32)
        reproject(
            source=blank_src,
            destination=dst_cov,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=dst_transform,
            dst_crs=crs_metric,
            resampling=Resampling.average,
            src_nodata=None,
            dst_nodata=0.0,
        )

    rows_idx, cols_idx = np.meshgrid(np.arange(nrows), np.arange(ncols), indexing="ij")
    rows_flat = rows_idx.ravel()
    cols_flat = cols_idx.ravel()
    x_m = minx + (cols_flat + 0.5) * cell
    y_m = maxy - (rows_flat + 0.5) * cell

    t_to_ll = Transformer.from_crs(crs_metric, "EPSG:4326", always_xy=True)
    lon, lat = t_to_ll.transform(x_m, y_m)

    # Anchor spatial CV blocks at exact multiples of block_size_m
    bx = np.floor(x_m / block).astype(np.int64)
    by = np.floor(y_m / block).astype(np.int64)
    block_ids = [f"b_{x}_{y}" for x, y in zip(bx, by, strict=False)]
    cell_ids = [f"c_{r}_{c}" for r, c in zip(rows_flat, cols_flat, strict=False)]

    cov_flat = np.clip(dst_cov.ravel(), 0.0, 1.0).astype(np.float64)
    in_study = cov_flat >= cfg.grid.min_footprint_coverage

    df = pd.DataFrame(
        {
            "cell_id": cell_ids,
            "row": rows_flat.astype(np.int64),
            "col": cols_flat.astype(np.int64),
            "x_m": x_m.astype(np.float64),
            "y_m": y_m.astype(np.float64),
            "lon": np.asarray(lon, dtype=np.float64),
            "lat": np.asarray(lat, dtype=np.float64),
            "area_m2": np.full(len(rows_flat), float(cell * cell), dtype=np.float64),
            "block_id": block_ids,
            "footprint_coverage": cov_flat,
            "in_study_area": in_study,
        }
    )
    assert_no_extreme_values(df)
    GridSchema.validate(df)
    return df


def run_grid(force: bool = False, profile: str | None = None) -> Path:
    """Build canonical EPSG:3577 grid and write `<artifacts_dir>/grid.parquet`."""
    cfg = load_config(profile=profile)
    gdb_path = find_input_gdb(cfg.paths.raw_dir)
    check_study_area_matches_raster(cfg, gdb_path)

    assert cfg.paths.artifacts_dir is not None
    out_path = cfg.paths.artifacts_dir / "grid.parquet"
    cache_dir = cfg.paths.interim_dir / ".cache"
    step_key = compute_step_key(cfg.config_hash(), [], extra=f"grid:{cfg.grid.active_profile}")
    if is_step_cached(cache_dir, f"grid_{cfg.grid.active_profile}", step_key, [out_path], force):
        print(f"[grid] Cached {out_path} is up to date.")
        return out_path

    print(
        f"[grid] Building {cfg.grid.cell_size_m} m grid "
        f"(profile={cfg.grid.active_profile}, block={cfg.grid.block_size_m} m)..."
    )
    df = build_grid_dataframe(cfg, gdb_path)
    cfg.paths.artifacts_dir.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False)
    write_step_cache(cache_dir, f"grid_{cfg.grid.active_profile}", step_key)

    valid_df = df[df["in_study_area"]]
    n_blocks = valid_df["block_id"].nunique()
    print(
        f"[grid] Wrote {out_path}: {len(df):,} total cells, "
        f"{len(valid_df):,} in_study_area, {n_blocks} spatial blocks."
    )
    return out_path
