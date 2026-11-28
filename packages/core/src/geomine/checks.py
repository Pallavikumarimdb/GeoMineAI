"""Data validation and leakage-guard checks. Fail loudly on violations."""

from __future__ import annotations

import pandas as pd

from geomine.config import LayersConfig


def assert_no_ga_baseline_columns(
    feature_columns: list[str],
    layers_cfg: LayersConfig,
) -> None:
    """Fail if any GA baseline output layer appears as a feature column."""
    ga_layers = {
        name.lower()
        for name, entry in layers_cfg.layers.items()
        if entry.role == "ga_baseline_output"
    }
    for col in feature_columns:
        col_lower = col.lower()
        for ga in ga_layers:
            if ga in col_lower:
                raise ValueError(
                    f"Leakage violation: GA baseline layer '{ga}' found in feature '{col}'."
                )


def assert_grid_alignment(df: pd.DataFrame, grid_cell_ids: pd.Series) -> None:
    """Fail if row count or cell_ids do not match the canonical grid."""
    if len(df) != len(grid_cell_ids):
        raise ValueError(f"Row count mismatch: expected {len(grid_cell_ids)}, got {len(df)}.")
    if df["cell_id"].duplicated().any():
        raise ValueError("Duplicate cell_id values detected.")
    if not df["cell_id"].isin(set(grid_cell_ids)).all():
        raise ValueError("Found cell_id values not present in canonical grid.")
