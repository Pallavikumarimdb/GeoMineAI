"""Phase 3: Raster → grid feature extraction.

For each mineral-system family in the registry, this module:
  1. Opens every constituent tier raster from IOCG_Input_Data.gdb.
  2. Reprojects it onto the canonical EPSG:3577 grid using its own affine
     transform and ``Resampling.average`` (preserves coverage fraction).
  3. Converts raw [0,1000] integer values to [0,1] coverage fractions.
  4. Aggregates tiers within each family according to the registry rule
     (``sum_clip``, ``max``, or ``passthrough``).
  5. Writes ``features.parquet`` and ``coverage.parquet``.

``ga_baseline.parquet`` is written separately and must NEVER be joined into
``features.parquet``.
"""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import Resampling, reproject

from geomine.cache import compute_step_key, is_step_cached, write_step_cache
from geomine.checks import (
    assert_grid_alignment,
    assert_layer_sources,
    assert_no_extreme_values,
    assert_no_ga_baseline_columns,
)
from geomine.config import GeoMineConfig, load_config
from geomine.contracts import FeaturesSchema
from geomine.features.registry import FAMILY_REGISTRY, AggRule
from geomine.io.download import find_all_gdb_paths

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _find_input_gdb(raw_dir: Path) -> Path:
    """Locate ``IOCG_Input_Data.gdb`` in the raw data directory."""
    for p in find_all_gdb_paths(raw_dir):
        if p.name == "IOCG_Input_Data.gdb":
            return p
    raise FileNotFoundError(f"IOCG_Input_Data.gdb not found under {raw_dir}")


def _find_prospectivity_gdb(raw_dir: Path) -> Path:
    """Locate ``IOCG_Prospectivity.gdb`` in the raw data directory."""
    for p in find_all_gdb_paths(raw_dir):
        if p.name == "IOCG_Prospectivity.gdb":
            return p
    raise FileNotFoundError(f"IOCG_Prospectivity.gdb not found under {raw_dir}")


def _make_dst_transform(grid_df: pd.DataFrame, cell: int):
    """Return the affine transform and (nrows, ncols) for the canonical EPSG:3577 grid."""
    from affine import Affine

    minx = float(grid_df["x_m"].min() - 0.5 * cell)
    maxy = float(grid_df["y_m"].max() + 0.5 * cell)
    nrows = int(grid_df["row"].max() + 1)
    ncols = int(grid_df["col"].max() + 1)
    dst_transform = Affine.translation(minx, maxy) * Affine.scale(cell, -cell)
    return dst_transform, nrows, ncols


def _reproject_layer(
    band_path: str,
    dst_transform,
    nrows: int,
    ncols: int,
    dst_crs: str,
) -> np.ndarray:
    """Reproject one raster band to the canonical EPSG:3577 grid.

    Uses Resampling.average so the output is a proper coverage fraction in
    [0, 1] when the source is binary.  Integer rasters (0–1000) are cast to
    float32 before reprojection; division by 1000 is applied afterwards.

    Returns a 1-D array aligned with the flattened (row-major) canonical grid.
    """
    with rasterio.open(band_path) as src:
        # Read as float32 to avoid integer overflow in Resampling.average
        data = src.read(1).astype(np.float32)
        src_transform = src.transform
        src_crs = src.crs

        dst_arr = np.zeros((nrows, ncols), dtype=np.float32)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            reproject(
                source=data,
                destination=dst_arr,
                src_transform=src_transform,
                src_crs=src_crs,
                dst_transform=dst_transform,
                dst_crs=dst_crs,
                resampling=Resampling.average,
                src_nodata=None,
                dst_nodata=0.0,
            )
    return dst_arr.ravel()


def _aggregate_tiers(
    tier_arrays: list[np.ndarray],
    rule: AggRule,
) -> np.ndarray:
    """Combine multiple tier arrays into one family-level array."""
    if len(tier_arrays) == 1 or rule == "passthrough":
        return tier_arrays[0]
    stacked = np.stack(tier_arrays, axis=0)  # shape: (n_tiers, n_cells)
    if rule == "max":
        return stacked.max(axis=0)
    if rule == "sum_clip":
        return np.clip(stacked.sum(axis=0), 0.0, 1.0)
    raise ValueError(f"Unknown aggregation rule: {rule!r}")


# ---------------------------------------------------------------------------
# Main extraction routines
# ---------------------------------------------------------------------------


def extract_features(
    cfg: GeoMineConfig,
    grid_df: pd.DataFrame,
    gdb_path: Path,
) -> pd.DataFrame:
    """Reproject and aggregate all 18 families onto the canonical grid.

    Returns a DataFrame with columns: ``cell_id`` + one column per family.
    NaN is set for cells outside the study area (never imputed here).
    """
    cell = cfg.grid.cell_size_m
    dst_crs = cfg.grid.crs_metric
    dst_transform, nrows, ncols = _make_dst_transform(grid_df, cell)
    in_study = grid_df["in_study_area"].to_numpy()

    result: dict[str, Any] = {"cell_id": grid_df["cell_id"].to_numpy()}

    for spec in FAMILY_REGISTRY:
        tier_arrays: list[np.ndarray] = []
        for layer_name in spec.layers:
            band_path = f"OpenFileGDB:{gdb_path}:{layer_name}"
            raw = _reproject_layer(band_path, dst_transform, nrows, ncols, dst_crs)
            # Convert raw [0, 1000] int to [0, 1] coverage fraction
            coverage = raw / 1000.0
            tier_arrays.append(coverage)

        family_arr = _aggregate_tiers(tier_arrays, spec.agg)
        # Mask cells outside study area as NaN
        family_arr = family_arr.astype(np.float64)
        family_arr[~in_study] = np.nan
        result[spec.family] = family_arr

        n_valid = int(np.isfinite(family_arr).sum())
        pct_nonzero = float((family_arr[in_study] > 0).mean() * 100)
        print(
            f"[features] {spec.family:4s} ({spec.agg:11s}) "
            f"valid={n_valid:,}, nonzero={pct_nonzero:.1f}%"
        )

    df = pd.DataFrame(result)
    # Leakage and integrity guards
    assert_layer_sources(cfg.layers)
    assert_no_ga_baseline_columns(
        [c for c in df.columns if c != "cell_id"],
        cfg.layers,
    )
    assert_grid_alignment(df, grid_df["cell_id"])
    assert_no_extreme_values(df)
    FeaturesSchema.validate(df)
    return df


def build_coverage_flags(
    features_df: pd.DataFrame,
    grid_df: pd.DataFrame,
) -> pd.DataFrame:
    """Build per-cell evidence coverage flags from the feature table.

    Columns:
      - ``cell_id``
      - ``has_geology``: any geology_mapping family has non-zero coverage
      - ``has_geophysics``: any geophysics family has non-zero coverage
      - ``has_crustal``: any crustal_model family has non-zero coverage
      - ``n_missing_families``: count of families with NaN (outside study area)
      - ``coverage_flag``: pipe-delimited list of active evidence bases
    """
    geology_families = [s.family for s in FAMILY_REGISTRY if "geology_mapping" in s.evidence_basis]
    geophys_families = [s.family for s in FAMILY_REGISTRY if "geophysics" in s.evidence_basis]
    crustal_families = [s.family for s in FAMILY_REGISTRY if "crustal_model" in s.evidence_basis]
    all_families = [s.family for s in FAMILY_REGISTRY]

    fdf = features_df.set_index("cell_id")

    has_geo = (fdf[geology_families].fillna(0) > 0).any(axis=1)
    has_gph = (fdf[geophys_families].fillna(0) > 0).any(axis=1)
    has_cru = (fdf[crustal_families].fillna(0) > 0).any(axis=1)
    n_miss = fdf[all_families].isna().sum(axis=1)

    flags = []
    for geo, gph, cru in zip(has_geo, has_gph, has_cru, strict=False):
        parts = []
        if geo:
            parts.append("geology_mapping")
        if gph:
            parts.append("geophysics")
        if cru:
            parts.append("crustal_model")
        flags.append("|".join(parts) if parts else "none")

    cov_df = pd.DataFrame(
        {
            "cell_id": fdf.index.to_numpy(),
            "has_geology": has_geo.to_numpy(),
            "has_geophysics": has_gph.to_numpy(),
            "has_crustal": has_cru.to_numpy(),
            "n_missing_families": n_miss.to_numpy(),
            "coverage_flag": flags,
        }
    )
    return cov_df


def extract_ga_baseline(
    cfg: GeoMineConfig,
    grid_df: pd.DataFrame,
    gdb_path: Path,
) -> pd.DataFrame:
    """Reproject GA output rasters onto the canonical grid.

    IMPORTANT: This artifact is NEVER joined into features.parquet.
    It is stored separately for comparison only.

    Float nodata (3.4e38) is masked to NaN before any output.
    """
    cell = cfg.grid.cell_size_m
    dst_crs = cfg.grid.crs_metric
    dst_transform, nrows, ncols = _make_dst_transform(grid_df, cell)
    in_study = grid_df["in_study_area"].to_numpy()

    ga_layer_names = [
        name
        for name, entry in cfg.layers.layers.items()
        if entry.role.startswith("ga_baseline") and entry.source_gdb == "IOCG_Prospectivity.gdb"
    ]

    result: dict[str, Any] = {"cell_id": grid_df["cell_id"].to_numpy()}
    NODATA_THRESHOLD = 1e30

    for layer_name in sorted(ga_layer_names):
        band_path = f"OpenFileGDB:{gdb_path}:{layer_name}"
        try:
            with rasterio.open(band_path) as src:
                data = src.read(1).astype(np.float64)
                # Mask GA float nodata (3.4e38 and similar large sentinels)
                data[data > NODATA_THRESHOLD] = np.nan
                data[data < -NODATA_THRESHOLD] = np.nan
                src_transform = src.transform
                src_crs = src.crs

            dst_arr = np.full((nrows, ncols), np.nan, dtype=np.float64)
            # Reproject with float data; use Resampling.average
            dst_f32 = np.zeros((nrows, ncols), dtype=np.float32)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                reproject(
                    source=data.astype(np.float32),
                    destination=dst_f32,
                    src_transform=src_transform,
                    src_crs=src_crs,
                    dst_transform=dst_transform,
                    dst_crs=dst_crs,
                    resampling=Resampling.average,
                    src_nodata=3.4e38,
                    dst_nodata=np.nan,
                )
            dst_arr = dst_f32.astype(np.float64)
            # Re-mask nodata leakage (rasterio may output 0 for nodata)
            dst_arr[np.abs(dst_arr) > NODATA_THRESHOLD] = np.nan
            dst_flat = dst_arr.ravel()
            dst_flat[~in_study] = np.nan
            result[layer_name] = dst_flat
            print(f"[ga_baseline] Reprojected {layer_name}")
        except rasterio.errors.RasterioIOError as exc:
            print(f"[ga_baseline] WARNING: could not open {layer_name}: {exc}")
            result[layer_name] = np.full(len(grid_df), np.nan, dtype=np.float64)

    df = pd.DataFrame(result)
    # Must not contain unmasked extreme values
    assert_grid_alignment(df, grid_df["cell_id"])
    assert_no_extreme_values(df)
    return df


def _format_features_md(
    cfg: GeoMineConfig,
    features_df: pd.DataFrame,
    grid_df: pd.DataFrame,
) -> str:
    """Render docs/features.md with per-family coverage and non-zero summary stats."""
    valid_mask = grid_df["in_study_area"].to_numpy()
    fdf_valid = features_df.loc[valid_mask]
    lines = [
        f"# GeoMine Features (`{cfg.grid.active_profile}`, {cfg.grid.cell_size_m} m)",
        "",
        f"Valid study-area cells: {int(valid_mask.sum()):,} / {len(grid_df):,}",
        "",
        "| Family | Component | Agg | Leakage Risk | Coverage % | Min (nz) | Max | Mean (nz) |",
        "|---|---|---|---|---:|---:|---:|---:|",
    ]
    for spec in FAMILY_REGISTRY:
        vals = fdf_valid[spec.family].dropna()
        nz = vals[vals > 0]
        cov_pct = float((vals > 0).mean() * 100.0) if len(vals) else 0.0
        nz_min = float(nz.min()) if len(nz) else 0.0
        nz_max = float(vals.max()) if len(vals) else 0.0
        nz_mean = float(nz.mean()) if len(nz) else 0.0
        lines.append(
            f"| `{spec.family}` | {spec.component} | `{spec.agg}` | {spec.leakage_risk} | "
            f"{cov_pct:.1f}% | {nz_min:.4f} | {nz_max:.4f} | {nz_mean:.4f} |"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Step runner (called by CLI)
# ---------------------------------------------------------------------------


def run_features(force: bool = False, profile: str | None = None) -> Path:
    """Extract family-level features onto the grid and write artifacts.

    Outputs (in artifacts_dir):
      - ``features.parquet``: 18 family columns + cell_id
      - ``coverage.parquet``: evidence-base coverage flags per cell
      - ``ga_baseline.parquet``: GA output rasters (comparison only)
    """
    cfg = load_config(profile=profile)
    assert cfg.paths.artifacts_dir is not None

    art_dir = cfg.paths.artifacts_dir
    grid_path = art_dir / "grid.parquet"
    if not grid_path.exists():
        raise FileNotFoundError(f"Missing {grid_path}. Run `geomine grid` first.")

    out_features = art_dir / "features.parquet"
    out_coverage = art_dir / "coverage.parquet"
    out_ga = art_dir / "ga_baseline.parquet"
    cache_dir = cfg.paths.interim_dir / ".cache"
    step_key = compute_step_key(
        cfg.config_hash(), [grid_path], extra=f"features:{cfg.grid.active_profile}"
    )
    if is_step_cached(
        cache_dir,
        f"features_{cfg.grid.active_profile}",
        step_key,
        [out_features, out_coverage, out_ga],
        force,
    ):
        print(f"[features] Cached {out_features} is up to date.")
        return out_features

    raw_dir = cfg.paths.raw_dir
    input_gdb = _find_input_gdb(raw_dir)
    prosp_gdb = _find_prospectivity_gdb(raw_dir)

    grid_df = pd.read_parquet(grid_path)
    n_valid = int(grid_df["in_study_area"].sum())
    print(
        f"[features] Grid: {len(grid_df):,} total cells, {n_valid:,} in study area "
        f"(profile={cfg.grid.active_profile})"
    )

    print("[features] Extracting 18 families from IOCG_Input_Data.gdb ...")
    features_df = extract_features(cfg, grid_df, input_gdb)

    print("[features] Building coverage flags ...")
    coverage_df = build_coverage_flags(features_df, grid_df)

    print("[features] Extracting GA baseline rasters from IOCG_Prospectivity.gdb ...")
    ga_df = extract_ga_baseline(cfg, grid_df, prosp_gdb)

    art_dir.mkdir(parents=True, exist_ok=True)
    features_df.to_parquet(out_features, index=False)
    coverage_df.to_parquet(out_coverage, index=False)
    ga_df.to_parquet(out_ga, index=False)

    if cfg.paths.docs_dir is not None:
        cfg.paths.docs_dir.mkdir(parents=True, exist_ok=True)
        docs_path = cfg.paths.docs_dir / "features.md"
        docs_path.write_text(_format_features_md(cfg, features_df, grid_df), encoding="utf-8")

    write_step_cache(cache_dir, f"features_{cfg.grid.active_profile}", step_key)

    # --- Summary stats ---
    valid_mask = grid_df["in_study_area"].to_numpy()
    family_cols = [s.family for s in FAMILY_REGISTRY]
    fdf_valid = features_df.loc[valid_mask, family_cols]
    summary_lines = ["[features] Family summary (valid cells only):"]
    summary_lines.append(f"  {'Family':<8} {'Coverage%':>10} {'Min':>8} {'Max':>8} {'Mean':>8}")
    for col in family_cols:
        vals = fdf_valid[col].dropna()
        nonzero_pct = float((vals > 0).mean() * 100) if len(vals) else 0.0
        summary_lines.append(
            f"  {col:<8} {nonzero_pct:>9.1f}%"
            f" {vals.min():>8.4f} {vals.max():>8.4f} {vals.mean():>8.4f}"
        )
    print("\n".join(summary_lines))
    print(f"[features] Wrote {out_features}, {out_coverage}, {out_ga}")
    return out_features
