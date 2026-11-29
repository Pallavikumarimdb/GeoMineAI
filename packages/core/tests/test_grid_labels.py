"""Tests for Phase 2 grid config validators, study area check, and block alignment."""

from __future__ import annotations

import pytest
from geomine.config import GridConfig, GridProfile, StudyAreaConfig, load_config
from geomine.grid import check_study_area_matches_raster, find_input_gdb


def test_grid_config_block_size_and_divisibility_validator() -> None:
    sa = StudyAreaConfig(lon_min=132.8, lon_max=141.5, lat_min=-21.7, lat_max=-14.2)
    with pytest.raises(ValueError):
        GridConfig(study_area=sa, block_size_m=40000)

    with pytest.raises(ValueError, match="divisible"):
        GridConfig(
            study_area=sa,
            block_size_m=100000,
            profiles={"bad": GridProfile(cell_size_m=3000)},
            active_profile="bad",
        )


@pytest.mark.integration
def test_config_study_area_matches_raster_extent() -> None:
    cfg = load_config()
    gdb = find_input_gdb(cfg.paths.raw_dir)
    check_study_area_matches_raster(cfg, gdb)
