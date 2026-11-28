"""Data validation and leakage-guard checks. Fail loudly on violations."""

from __future__ import annotations

import pandas as pd

from geomine.config import LayersConfig


def is_ga_baseline_role(role: str) -> bool:
    """Return True for any GA baseline role (matches prefix `ga_baseline`)."""
    return role.startswith("ga_baseline")


def assert_no_ga_baseline_columns(
    feature_columns: list[str],
    layers_cfg: LayersConfig,
) -> None:
    """Fail if any GA baseline output layer appears as a feature column."""
    ga_layers = {
        name.lower() for name, entry in layers_cfg.layers.items() if is_ga_baseline_role(entry.role)
    }
    for col in feature_columns:
        col_lower = col.lower()
        for ga in ga_layers:
            if ga in col_lower:
                raise ValueError(
                    f"Leakage violation: GA baseline layer '{ga}' found in feature '{col}'."
                )


def assert_layer_sources(layers_cfg: LayersConfig) -> None:
    """Enforce provenance: feature_candidate -> IOCG_Input_Data.gdb only;
    ga_baseline* -> IOCG_Prospectivity.gdb only.
    """
    for name, entry in layers_cfg.layers.items():
        if entry.role == "feature_candidate" and entry.source_gdb != "IOCG_Input_Data.gdb":
            raise ValueError(
                f"Layer '{name}' has role 'feature_candidate' but source_gdb='{entry.source_gdb}' "
                "(must be 'IOCG_Input_Data.gdb')."
            )
        if is_ga_baseline_role(entry.role) and entry.source_gdb != "IOCG_Prospectivity.gdb":
            raise ValueError(
                f"Layer '{name}' has GA baseline role '{entry.role}' but "
                f"source_gdb='{entry.source_gdb}' (must be 'IOCG_Prospectivity.gdb')."
            )


def assert_grid_alignment(df: pd.DataFrame, grid_cell_ids: pd.Series) -> None:
    """Fail if row count or cell_ids do not match the canonical grid."""
    if len(df) != len(grid_cell_ids):
        raise ValueError(f"Row count mismatch: expected {len(grid_cell_ids)}, got {len(df)}.")
    if df["cell_id"].duplicated().any():
        raise ValueError("Duplicate cell_id values detected.")
    if not df["cell_id"].isin(set(grid_cell_ids)).all():
        raise ValueError("Found cell_id values not present in canonical grid.")


def assert_no_extreme_values(df: pd.DataFrame, threshold: float = 1e30) -> None:
    """Fail if any numeric column contains unmasked sentinel/nodata values > threshold."""
    num_df = df.select_dtypes(include="number")
    for col in num_df.columns:
        vals = num_df[col].dropna()
        if not vals.empty and (vals.abs() > threshold).any():
            max_abs = float(vals.abs().max())
            raise ValueError(
                f"Unmasked extreme value in '{col}': |x|={max_abs:.3e} > {threshold:.1e}"
            )
