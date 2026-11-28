"""Unit tests for Phase 1 inventory, role classification, and source checks."""

from __future__ import annotations

import pytest
from geomine.checks import (
    assert_layer_sources,
    assert_no_extreme_values,
    assert_no_ga_baseline_columns,
)
from geomine.config import LayerEntry, LayersConfig
from geomine.inventory import infer_family, propose_layer_role
from geomine.io.gdb import LayerMetadata


def test_propose_layer_role_flags_leakage() -> None:
    lyr = LayerMetadata(
        name="IOCG_deposits_known",
        kind="vector",
        source_gdb="IOCG_Input_Data.gdb",
        status="ok",
    )
    entry = propose_layer_role(lyr)
    assert entry.role == "possible_leakage"
    assert entry.leakage_risk == "high"


def test_propose_layer_role_flags_ga_baselines() -> None:
    final_lyr = LayerMetadata(
        name="IOCG_Final", kind="raster", source_gdb="IOCG_Prospectivity.gdb", status="ok"
    )
    cons_lyr = LayerMetadata(
        name="IOCG_C", kind="raster", source_gdb="IOCG_Prospectivity.gdb", status="ok"
    )
    assert propose_layer_role(final_lyr).role == "ga_baseline_comprehensive"
    assert propose_layer_role(cons_lyr).role == "ga_baseline_consistent"


def test_propose_layer_role_blank_raster_is_grid_template() -> None:
    lyr = LayerMetadata(
        name="Blank_raster", kind="raster", source_gdb="IOCG_Input_Data.gdb", status="ok"
    )
    entry = propose_layer_role(lyr)
    assert entry.role == "grid_template"


def test_infer_family() -> None:
    assert infer_family("T1b1_norm_int") == "T1b"
    assert infer_family("T1a_norm_int") == "T1a"
    assert infer_family("D2d_norm_int") == "D2"
    assert infer_family("P2a_norm_int") == "P2"
    assert infer_family("S3b_norm_int") == "S3"
    assert infer_family("P1_norm_int") == "P1"


def test_assert_layer_sources_enforced() -> None:
    valid = LayersConfig(
        layers={
            "P1_norm_int": LayerEntry(
                role="feature_candidate", source_gdb="IOCG_Input_Data.gdb", component="pathway"
            ),
            "IOCG_Final": LayerEntry(
                role="ga_baseline_comprehensive", source_gdb="IOCG_Prospectivity.gdb"
            ),
        }
    )
    assert_layer_sources(valid)

    bad_feature = LayersConfig(
        layers={
            "P1_norm_int": LayerEntry(
                role="feature_candidate", source_gdb="IOCG_Prospectivity.gdb", component="pathway"
            )
        }
    )
    with pytest.raises(ValueError, match="IOCG_Input_Data.gdb"):
        assert_layer_sources(bad_feature)

    bad_ga = LayersConfig(
        layers={
            "IOCG_Final": LayerEntry(
                role="ga_baseline_comprehensive", source_gdb="IOCG_Input_Data.gdb"
            )
        }
    )
    with pytest.raises(ValueError, match="IOCG_Prospectivity.gdb"):
        assert_layer_sources(bad_ga)


def test_assert_no_ga_baseline_columns() -> None:
    cfg = LayersConfig(
        layers={
            "IOCG_Final": LayerEntry(
                role="ga_baseline_comprehensive", source_gdb="IOCG_Prospectivity.gdb"
            ),
            "IOCG_C": LayerEntry(
                role="ga_baseline_consistent", source_gdb="IOCG_Prospectivity.gdb"
            ),
        }
    )
    assert_no_ga_baseline_columns(["P1_pathway", "T1b_deposition"], cfg)
    with pytest.raises(ValueError, match="Leakage violation"):
        assert_no_ga_baseline_columns(["iocg_final_score"], cfg)


def test_assert_no_extreme_values() -> None:
    import pandas as pd

    ok_df = pd.DataFrame({"cell_id": ["c_0_0"], "val": [0.5]})
    assert_no_extreme_values(ok_df)

    bad_df = pd.DataFrame({"cell_id": ["c_0_0"], "val": [3.4e38]})
    with pytest.raises(ValueError, match="Unmasked extreme value"):
        assert_no_extreme_values(bad_df)
