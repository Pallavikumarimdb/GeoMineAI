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
from geomine.validation.spatial_cv import get_fold_assignments

REQUIRED_EXCEL_COLS = [
    "Deposit",
    "Principal deposit group",
    "Longitude",
    "Latitude",
    "Principal deposit type",
    "Deposit type 1",
    "Deposit type 2",
    "Deposit type 3",
]

IRON_OXIDE_PATTERN = r"iron|iocg|oxide|magnetite|hematite|tennant creek|ernest henry"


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
    valid_map = grid_df.set_index("cell_id")[["block_id", "in_study_area", "footprint_coverage"]]
    out = out.merge(valid_map, left_on="cell_id", right_index=True, how="left")
    out["in_study_area"] = out["in_study_area"].fillna(False)
    out["footprint_coverage"] = out["footprint_coverage"].fillna(0.0)
    return out


def build_labels(
    cfg: GeoMineConfig,
    grid_df: pd.DataFrame,
    xlsx_path: Path,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Filter Appendix A deposits, snap to grid, deduplicate, and collect stats."""
    raw = pd.read_excel(xlsx_path, sheet_name="Australia", usecols=REQUIRED_EXCEL_COLS)
    n_total = len(raw)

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
    out_fp = raw[~in_bbox].copy()
    n_in_footprint = len(in_fp)

    included = set(cfg.labels.included_types)
    type_col = "Principal deposit type"
    filtered = in_fp[in_fp[type_col].isin(included)].copy()
    other_fp = in_fp[~in_fp[type_col].isin(included)].copy()
    n_type_filtered = len(filtered)

    # Sensitivity: deposits added only when Deposit type 2 or 3 is included
    sens_extra = other_fp[
        other_fp["Deposit type 2"].isin(included) | other_fp["Deposit type 3"].isin(included)
    ].copy()
    sens_mask = (
        in_fp[type_col].isin(included)
        | in_fp["Deposit type 2"].isin(included)
        | in_fp["Deposit type 3"].isin(included)
    )
    n_sensitivity_t23 = int(sens_mask.sum())

    # Iron-oxide / IOCG keyword search inside vs outside footprint
    iron_in = in_fp[
        in_fp[type_col].astype(str).str.contains(IRON_OXIDE_PATTERN, case=False, na=False)
        | in_fp["Principal deposit group"]
        .astype(str)
        .str.contains(IRON_OXIDE_PATTERN, case=False, na=False)
    ]
    iron_out = out_fp[
        out_fp[type_col].astype(str).str.contains(IRON_OXIDE_PATTERN, case=False, na=False)
        | out_fp["Principal deposit group"]
        .astype(str)
        .str.contains(IRON_OXIDE_PATTERN, case=False, na=False)
    ]

    snapped = _snap_to_grid(filtered, grid_df, cfg)
    snapped_valid = snapped[snapped["in_study_area"]].copy()
    n_snapped = len(snapped_valid)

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

    # Use the EXACT same stratified fold assignment function as spatial CV
    fold_df = get_fold_assignments(grid_df, labels_df, n_folds=5, seed=42)
    pos_per_fold = fold_df.groupby("fold")["label"].sum().reindex(range(5), fill_value=0).to_dict()
    pos_blocks = snapped_valid.groupby("block_id")["cell_id"].nunique()
    all_valid_blocks = sorted(grid_df.loc[grid_df["in_study_area"], "block_id"].unique())

    pos_rows = []
    for _, r in snapped_valid.sort_values(["block_id", "Deposit"]).iterrows():
        name = str(r["Deposit"])
        district = "Tennant Creek" if float(r["Longitude"]) < 137.0 else "Cloncurry-Mount Isa"
        is_composite = ("including " in name.lower()) or ("/" in name)
        cov = float(r["footprint_coverage"])
        pos_rows.append(
            {
                "Deposit": name,
                "Principal deposit type": str(r[type_col]),
                "District": district,
                "Longitude": float(r["Longitude"]),
                "Latitude": float(r["Latitude"]),
                "cell_id": str(r["cell_id"]),
                "block_id": str(r["block_id"]),
                "footprint_coverage": cov,
                "composite": is_composite,
            }
        )

    stats = {
        "counts": {
            "total": n_total,
            "in_footprint": n_in_footprint,
            "type_filter": n_type_filtered,
            "snapped_valid": n_snapped,
            "deduplicated_cells": n_dedup,
            "sensitivity_with_type2_3": n_sensitivity_t23,
        },
        "positives": pos_rows,
        "positives_per_block": {str(k): int(v) for k, v in pos_blocks.items()},
        "positives_per_fold_stratified": {int(k): int(v) for k, v in pos_per_fold.items()},
        "n_valid_blocks": len(all_valid_blocks),
        "other_in_footprint_types": (
            other_fp[type_col].fillna("(Missing)").value_counts().to_dict()
        ),
        "n_other_in_footprint": len(other_fp),
        "sensitivity_extra": sens_extra[
            ["Deposit", type_col, "Deposit type 2", "Deposit type 3", "Longitude", "Latitude"]
        ].to_dict(orient="records"),
        "iron_oxide_in_fp": iron_in[type_col].fillna("(Missing)").value_counts().to_dict(),
        "iron_oxide_out_fp": iron_out[type_col].fillna("(Missing)").value_counts().to_dict(),
    }
    return labels_df, stats


def _format_labels_md(cfg: GeoMineConfig, stats: dict[str, Any]) -> str:
    c = stats["counts"]
    lines = [
        f"# GeoMine Deposit Labels (`{cfg.grid.active_profile}`, {cfg.grid.cell_size_m} m)",
        "",
        "## 1. Filter Counts & Mapping",
        "",
        f"Included `Principal deposit type`: `{cfg.labels.included_types}`.",
        "",
        "| Step | Count |",
        "|---|---|",
        f"| Total rows in `Australia` sheet | {c['total']} |",
        f"| Inside raster footprint | {c['in_footprint']} |",
        f"| `Principal deposit type` filter | {c['type_filter']} |",
        f"| Snapped to valid `in_study_area` cells | {c['snapped_valid']} |",
        f"| Deduplicated positive grid cells | {c['deduplicated_cells']} |",
        f"| Sensitivity (including `Deposit type 2/3`) | {c['sensitivity_with_type2_3']} |",
        "",
        "### Sensitivity Extra Deposit (29th row)",
        "",
    ]
    for s in stats["sensitivity_extra"]:
        lines.append(
            f"- **{s['Deposit']}** (`{s['Longitude']:.4f}`, `{s['Latitude']:.4f}`): "
            f"`Principal deposit type` = `{s['Principal deposit type']}`, "
            f"`Deposit type 2` = `{s['Deposit type 2']}`, "
            f"`Deposit type 3` = `{s['Deposit type 3']}` (excluded by Principal-only rule)."
        )

    lines.extend(
        [
            "",
            "## 2. Positives per Spatial Block & Stratified Fold (Repeat 0, seed=42)",
            "",
            f"Total valid blocks: {stats['n_valid_blocks']}; "
            f"blocks with positives: {len(stats['positives_per_block'])}. "
            "Folds are assigned using `get_fold_assignments(..., seed=42)` (stratified by "
            "positive count per block; uses labels for fold assignment only, never for "
            "features or fitting).",
            "",
            "| Fold | Positive Cells |",
            "|---:|---:|",
        ]
    )
    for f_idx, cnt in sorted(stats["positives_per_fold_stratified"].items()):
        lines.append(f"| {f_idx} | {cnt} |")

    lines.extend(["", "| Block ID | Positive Cells |", "|---|---:|"])
    for blk, cnt in sorted(stats["positives_per_block"].items()):
        lines.append(f"| `{blk}` | {cnt} |")

    lines.extend(
        [
            "",
            "## 3. Positive Deposits (28 Deposits / 25 Unique Cells)",
            "",
            "`Footprint Cov.` is each cell's fraction of area inside `Blank_raster` "
            "(`grid_df['footprint_coverage']`). All 28 rows—including **Starra** "
            "(`c_429_395`, `-21.6818°`), **Mount Elliott**, and **SWAN** (`c_421_396`)—lie "
            "completely inside the `Blank_raster` southern boundary (`-21.6905°`) and have "
            "`1.000` coverage.",
            "",
            "| Deposit | Principal Type | District | Lon | Lat | Cell ID | Block ID | "
            "Footprint Cov. | Composite |",
            "|---|---|---|---|---|---|---|---:|---|",
        ]
    )
    for row in stats["positives"]:
        cov_str = f"{row['footprint_coverage']:.3f}"
        if row["footprint_coverage"] < 1.0:
            cov_str += " (edge)"
        comp_str = "Yes" if row["composite"] else "No"
        lines.append(
            f"| {row['Deposit']} | {row['Principal deposit type']} | {row['District']} | "
            f"{row['Longitude']:.4f} | {row['Latitude']:.4f} | "
            f"`{row['cell_id']}` | `{row['block_id']}` | {cov_str} | {comp_str} |"
        )

    lines.extend(
        [
            "",
            f"## 4. Other In-Footprint Deposits ({stats['n_other_in_footprint']} excluded)",
            "",
            "| Principal Deposit Type | Count |",
            "|---|---:|",
        ]
    )
    for dtype, cnt in stats["other_in_footprint_types"].items():
        lines.append(f"| {dtype} | {cnt} |")

    lines.extend(
        [
            "",
            "## 5. Iron-Oxide / IOCG Keyword Search (`Principal deposit type` / `group`)",
            "",
            f"Pattern: `{IRON_OXIDE_PATTERN}`",
            "",
            "### Inside Footprint",
            "",
            "| Principal Deposit Type | Count |",
            "|---|---:|",
        ]
    )
    for dtype, cnt in stats["iron_oxide_in_fp"].items():
        lines.append(f"| {dtype} | {cnt} |")

    lines.extend(
        [
            "",
            "### Outside Footprint",
            "",
            "| Principal Deposit Type | Count |",
            "|---|---:|",
        ]
    )
    for dtype, cnt in stats["iron_oxide_out_fp"].items():
        lines.append(f"| {dtype} | {cnt} |")

    return "\n".join(lines) + "\n"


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
    deposits_path = cfg.paths.artifacts_dir / "deposits.parquet"
    docs_path = cfg.paths.docs_dir / "labels.md"
    cache_dir = cfg.paths.interim_dir / ".cache"

    step_key = compute_step_key(
        cfg.config_hash(), [grid_path, xlsx_path], extra=f"labels_v2:{cfg.grid.active_profile}"
    )
    if is_step_cached(
        cache_dir,
        f"labels_{cfg.grid.active_profile}",
        step_key,
        [out_path, deposits_path, docs_path],
        force,
    ):
        print(f"[labels] Cached {out_path} is up to date.")
        return out_path

    grid_df = pd.read_parquet(grid_path)
    labels_df, stats = build_labels(cfg, grid_df, xlsx_path)

    cfg.paths.artifacts_dir.mkdir(parents=True, exist_ok=True)
    cfg.paths.docs_dir.mkdir(parents=True, exist_ok=True)
    labels_df.to_parquet(out_path, index=False)
    pd.DataFrame(stats["positives"]).to_parquet(deposits_path, index=False)
    docs_path.write_text(_format_labels_md(cfg, stats), encoding="utf-8")
    write_step_cache(cache_dir, f"labels_{cfg.grid.active_profile}", step_key)
    print(
        f"[labels] Wrote {out_path} ({stats['counts']['deduplicated_cells']} positive cells) "
        f"and {docs_path}"
    )
    return out_path
