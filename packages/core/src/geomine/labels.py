"""Deposit label extraction, filtering, snapping, and deduplication."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from pyproj import Transformer

from geomine.cache import compute_step_key, is_step_cached, write_step_cache
from geomine.checks import assert_grid_alignment, assert_no_extreme_values
from geomine.config import GeoMineConfig, load_config
from geomine.contracts import LabelsSchema

REQUIRED_EXCEL_COLS = [
    "Deposit",
    "Longitude",
    "Latitude",
    "Principal deposit type",
    "Deposit type 1",
    "Deposit type 2",
    "Deposit type 3",
]


def _snap_to_grid(
    dep_df: pd.DataFrame,
    grid_df: pd.DataFrame,
    cfg: GeoMineConfig,
) -> pd.DataFrame:
    """Reproject deposit lon/lat (EPSG:4283) to EPSG:3577 and snap to nearest grid cell."""
    cell = cfg.grid.cell_size_m
    minx = float(grid_df["x_m"].min() - 0.5 * cell)
    maxy = float(grid_df["y_m"].max() + 0.5 * cell)
    nrows = int(grid_df["row"].max() + 1)
    ncols = int(grid_df["col"].max() + 1)

    t = Transformer.from_crs(cfg.grid.crs_source, cfg.grid.crs_metric, always_xy=True)
    x_m, y_m = t.transform(dep_df["Longitude"].to_numpy(), dep_df["Latitude"].to_numpy())
    cols = np.floor((x_m - minx) / cell).astype(np.int64)
    rows = np.floor((maxy - y_m) / cell).astype(np.int64)

    in_bounds = (rows >= 0) & (rows < nrows) & (cols >= 0) & (cols < ncols)
    out = dep_df.copy()
    out["row"] = rows
    out["col"] = cols
    out["cell_id"] = [
        f"c_{r}_{c}" if ok else "" for r, c, ok in zip(rows, cols, in_bounds, strict=False)
    ]
    valid_map = grid_df.set_index("cell_id")[["block_id", "in_study_area"]]
    out = out.merge(valid_map, left_on="cell_id", right_index=True, how="left")
    out["in_study_area"] = out["in_study_area"].fillna(False)
    return out


def build_labels(
    cfg: GeoMineConfig,
    grid_df: pd.DataFrame,
    xlsx_path: Path,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Filter Appendix A deposits, snap to grid, deduplicate, and collect Gate 2 stats."""
    raw = pd.read_excel(xlsx_path, sheet_name="Australia", usecols=REQUIRED_EXCEL_COLS)
    n_total = len(raw)

    # Filter to valid coordinates inside the raster footprint
    sa = cfg.grid.study_area
    has_coords = raw["Longitude"].notna() & raw["Latitude"].notna()
    in_bbox = (
        has_coords
        & (raw["Longitude"] >= sa.lon_min)
        & (raw["Longitude"] <= sa.lon_max)
        & (raw["Latitude"] >= sa.lat_min)
        & (raw["Latitude"] <= sa.lat_max)
    )
    in_fp = raw[in_bbox].copy()
    n_in_footprint = len(in_fp)

    # Filter by Principal deposit type
    included = set(cfg.labels.included_types)
    type_col = "Principal deposit type"
    filtered = in_fp[in_fp[type_col].isin(included)].copy()
    n_type_filtered = len(filtered)

    # Sensitivity: also check Deposit type 2 or 3
    sens_mask = (
        in_fp["Principal deposit type"].isin(included)
        | in_fp["Deposit type 2"].isin(included)
        | in_fp["Deposit type 3"].isin(included)
    )
    n_sensitivity_t23 = int(sens_mask.sum())

    # Snap to grid and restrict to valid study area cells
    snapped = _snap_to_grid(filtered, grid_df, cfg)
    snapped_valid = snapped[snapped["in_study_area"]].copy()
    n_snapped = len(snapped_valid)

    # Deduplicate to one positive per cell_id
    pos_counts = snapped_valid.groupby("cell_id").size().rename("n_deposits")
    n_dedup = len(pos_counts)

    labels_df = pd.DataFrame({"cell_id": grid_df["cell_id"]})
    labels_df = labels_df.merge(pos_counts, on="cell_id", how="left")
    labels_df["n_deposits"] = labels_df["n_deposits"].fillna(0).astype(np.int64)
    labels_df["label"] = (labels_df["n_deposits"] > 0).astype(np.int64)
    labels_df = labels_df[["cell_id", "label", "n_deposits"]]

    assert_grid_alignment(labels_df, grid_df["cell_id"])
    assert_no_extreme_values(labels_df)
    LabelsSchema.validate(labels_df)

    # Block distribution and 5-fold zero-positive check
    pos_blocks = snapped_valid.groupby("block_id")["cell_id"].nunique()
    all_valid_blocks = sorted(grid_df.loc[grid_df["in_study_area"], "block_id"].unique())
    fold_zero = []
    for f in range(5):
        f_blocks = set(all_valid_blocks[f::5])
        n_pos_fold = int(sum(pos_blocks.get(b, 0) for b in f_blocks))
        if n_pos_fold == 0:
            fold_zero.append(f)

    stats = {
        "counts": {
            "total": n_total,
            "in_footprint": n_in_footprint,
            "type_filter": n_type_filtered,
            "snapped_valid": n_snapped,
            "deduplicated_cells": n_dedup,
            "sensitivity_with_type2_3": n_sensitivity_t23,
        },
        "positives": snapped_valid[
            ["Deposit", "Principal deposit type", "Longitude", "Latitude", "cell_id", "block_id"]
        ]
        .sort_values(["block_id", "Deposit"])
        .to_dict(orient="records"),
        "positives_per_block": {str(k): int(v) for k, v in pos_blocks.items()},
        "n_valid_blocks": len(all_valid_blocks),
        "zero_positive_folds_5fold": fold_zero,
    }
    return labels_df, stats


def _format_labels_md(cfg: GeoMineConfig, stats: dict[str, Any]) -> str:
    c = stats["counts"]
    lines = [
        f"# GeoMine Deposit Labels (`{cfg.grid.active_profile}`, {cfg.grid.cell_size_m} m)",
        "",
        "## 1. Filter Counts",
        "",
        "| Step | Count |",
        "|---|---|",
        f"| Total rows in `Australia` sheet | {c['total']} |",
        f"| Inside raster footprint | {c['in_footprint']} |",
        f"| `Principal deposit type` in `{cfg.labels.included_types}` | {c['type_filter']} |",
        f"| Snapped to valid `in_study_area` cells | {c['snapped_valid']} |",
        f"| Deduplicated positive grid cells | {c['deduplicated_cells']} |",
        f"| Sensitivity (including `Deposit type 2/3`) | {c['sensitivity_with_type2_3']} |",
        "",
        "## 2. Positives per Spatial Block (`100 km`)",
        "",
        f"Total valid blocks: {stats['n_valid_blocks']}; "
        f"blocks with positives: {len(stats['positives_per_block'])}; "
        f"zero-positive folds (5-fold deterministic): {stats['zero_positive_folds_5fold']}",
        "",
        "| Block ID | Positive Cells |",
        "|---|---|",
    ]
    for blk, cnt in sorted(stats["positives_per_block"].items()):
        lines.append(f"| `{blk}` | {cnt} |")

    lines.extend(
        [
            "",
            "## 3. Positive Deposits",
            "",
            "| Deposit | Principal Type | Lon | Lat | Cell ID | Block ID |",
            "|---|---|---|---|---|---|",
        ]
    )
    for row in stats["positives"]:
        lines.append(
            f"| {row['Deposit']} | {row['Principal deposit type']} | "
            f"{row['Longitude']:.4f} | {row['Latitude']:.4f} | "
            f"`{row['cell_id']}` | `{row['block_id']}` |"
        )
    return "\n".join(lines)


def run_labels(force: bool = False, profile: str | None = None) -> Path:
    """Build deposit labels on the canonical grid and write `labels.parquet` & `docs/labels.md`."""
    cfg = load_config(profile=profile)
    assert cfg.paths.artifacts_dir is not None
    assert cfg.paths.docs_dir is not None

    grid_path = cfg.paths.artifacts_dir / "grid.parquet"
    if not grid_path.exists():
        raise FileNotFoundError(f"Missing {grid_path}. Run `geomine grid` first.")
    xlsx_path = cfg.paths.raw_dir / "149917_01_1.xlsx"
    out_path = cfg.paths.artifacts_dir / "labels.parquet"
    docs_path = cfg.paths.docs_dir / "labels.md"
    cache_dir = cfg.paths.interim_dir / ".cache"

    step_key = compute_step_key(
        cfg.config_hash(), [grid_path, xlsx_path], extra=f"labels:{cfg.grid.active_profile}"
    )
    if is_step_cached(
        cache_dir, f"labels_{cfg.grid.active_profile}", step_key, [out_path, docs_path], force
    ):
        print(f"[labels] Cached {out_path} is up to date.")
        return out_path

    grid_df = pd.read_parquet(grid_path)
    labels_df, stats = build_labels(cfg, grid_df, xlsx_path)

    cfg.paths.artifacts_dir.mkdir(parents=True, exist_ok=True)
    cfg.paths.docs_dir.mkdir(parents=True, exist_ok=True)
    labels_df.to_parquet(out_path, index=False)
    docs_path.write_text(_format_labels_md(cfg, stats), encoding="utf-8")
    write_step_cache(cache_dir, f"labels_{cfg.grid.active_profile}", step_key)
    print(
        f"[labels] Wrote {out_path} ({stats['counts']['deduplicated_cells']} positive cells) "
        f"and {docs_path}"
    )
    return out_path
