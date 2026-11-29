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

## Phases 3–8: Features, Baseline, Spatial CV, API, and Web UI
- Built 18 mineral-system feature families, zero-tuning geometric-mean baseline, 3-repeat 5-fold spatial block CV with 50 km buffering and LODO diagnostics, `EPSG:3857` PNG overlays, FastAPI REST API (`apps/api`), React + Leaflet SPA (`apps/web`), and Playwright E2E suite (`apps/web/e2e/`).

## Phase 9: Grounded AI Analyst & Evaluation Harness
- Implemented vendor-agnostic OpenAI-compatible LLM client, internal ASGI `ToolExecutor`, strict numeric groundedness checker with 1 repair round and deterministic fallback, session & rate-limit controls, `AnalystPanel` UI, and `eval/` harness (`questions.yaml`, `extra_dev.yaml`, `extra_heldout.yaml`, `run_eval.py`).
