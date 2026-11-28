"""Unit tests for Phase 1 inventory and role classification helpers."""

from __future__ import annotations

from geomine.inventory import propose_layer_role
from geomine.io.gdb import LayerMetadata


def test_propose_layer_role_flags_leakage() -> None:
    lyr = LayerMetadata(name="IOCG_deposits_known", kind="vector", status="ok")
    entry = propose_layer_role(lyr)
    assert entry.role == "possible_leakage"


def test_propose_layer_role_flags_ga_baseline() -> None:
    lyr = LayerMetadata(name="IOCG_overall_potential", kind="raster", status="ok")
    entry = propose_layer_role(lyr)
    assert entry.role == "ga_baseline_output"


def test_propose_layer_role_flags_unusable_on_error() -> None:
    lyr = LayerMetadata(name="broken_layer", kind="raster", status="error", error="boom")
    entry = propose_layer_role(lyr)
    assert entry.role == "unusable"
