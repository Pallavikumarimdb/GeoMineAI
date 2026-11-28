# AI Usage Log

This file records how AI assistance was used in each phase of GeoMine.

## Phase 0: Scaffold
- Scaffolded the `uv` workspace monorepo (`apps/`, `packages/core`, `config/`, `docs/`, `data/`, `artifacts/`), `Makefile`, `ruff`/`pytest` configuration, Typer CLI skeleton, Pydantic v2 config loader, caching utilities, and GDAL/rasterio verification.

## Phase 1: Download and inventory
- Implemented idempotent `geomine download` with SHA-256 checksums and ZIP extraction, plus `geomine inventory` inspecting both `IOCG_Input_Data.gdb` (32 rasters) and `IOCG_Prospectivity.gdb` (10 GA baseline rasters), `IOCG Assessment Criteria Table.xlsx`, and `149917_01_1.xlsx` (1,094 rows).
- Generated `docs/inventory.md`, `artifacts/inventory.json`, and proposed `config/layers.yaml` for Gate 1 review.

## Phase 2: Grid and labels
- Updated `config/grid.yaml` to profile-based (`dev` 5 km -> `artifacts_dev/`, `final` 2 km -> `artifacts/`) with `block_size_m=100000` divisibility validation and raster footprint bounds.
- Implemented `geomine grid` (reprojecting `Blank_raster` to `EPSG:3577` with snapped origin and shared `block_id`s) and `geomine labels` (filtering Appendix A deposits inside footprint, snapping, and deduplicating) -> `docs/labels.md`.
