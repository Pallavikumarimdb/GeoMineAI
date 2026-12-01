# GeoMine

**Track:** Software — Mineral prospectivity prototype and grounded AI analyst for iron oxide copper-gold (IOCG) deposits in the **Tennant Creek to Mount Isa** region, northern Australia (`EPSG:3577`, Australian Albers).

Contains data from Geoscience Australia, licensed under CC BY 4.0.

## Pipeline Architecture

```mermaid
flowchart LR
    D[download] --> I[inventory]
    I --> G["grid (EPSG:3577, 100 km blocks)"]
    G --> L["labels (IOCG deposits)"]
    G --> F["features (18 families) + ga_baseline (isolated)"]
    F --> B["baseline (geometric mean, eps=0.05)"]
    F --> T["train (3-repeat spatial block CV, 3 ablations)"]
    L --> T
    B --> X["explain (per-cell parquets + meta.json)"]
    T --> X
    X --> E["evaluate (pooled/buffered/LODO + validation.md)"]
    E --> API["apps/api (FastAPI on :8000)"]
    API --> ASK["/ask Grounded AI Analyst (ASGI tools + grounding.py)"]
    API --> WEB["apps/web (React + Leaflet SPA served at /)"]
    WEB --> ASK
```

## Hard Rules & Leakage Guards

1. **GA maps are comparison-only**: `IOCG_Final*` and `IOCG_C*` from `IOCG_Prospectivity.gdb` are stored separately in `ga_baseline.parquet` and never joined into `features.parquet` (enforced by `assert_no_ga_baseline_columns` and `assert_layer_sources`).
2. **No deposit-derived features**: Deposit locations are used only for labels. High-risk geological mapping layers (`S4`, `S5`, `T1a`, `T3`) are evaluated in dedicated ablations.
3. **Spatial block CV only**: 3 repeats of 5-fold stratified `100 km` block cross-validation (`spatial_block_cv_splits`). Stratifying blocks by positive count uses deposit labels for fold assignment only (never for features, scaling, imputation, or fitting). All imputers and scalers are fitted on training folds only.
4. **Explicit nodata handling**: Input `0` means "no evidence" (not missing); GA float nodata (`3.4e38`) is masked before aggregation and guarded by `assert_no_extreme_values`.

## Validation Results (`final` 2 km profile: 192,573 valid cells)

Pooled within-fold percentile ranks with `2000`-resample **block-level** 95% CIs (LODO CIs are **indicative: 4 blocks per district**). No winner is declared:

| Model | Pooled (n=25) AUC [Block CI] | Pooled Cap@10% | 50 km Buffered (n=20, 4 folds) AUC | LODO TC→MI (n=10) AUC | LODO MI→TC (n=15) AUC |
|---|---:|---:|---:|---:|---:|
| `no_high_risk` (LR, 14 fam) | 0.933 [0.884, 0.959] | 68.0% | 0.636 [0.405, 0.821] | 0.350 [0.241, 0.460] | 0.162 [0.074, 0.191] |
| `baseline` (geom. mean) | 0.898 [0.792, 0.965] | 80.0% | 0.920 [0.780, 0.973] | 0.800 [0.755, 0.868] | 0.975 [0.916, 0.992] |
| `all_families` (LR, 18 fam) | 0.894 [0.729, 0.969] | 76.0% | 0.666 [0.262, 0.906] | 0.235 [0.095, 0.450] | 0.547 [0.164, 0.663] |
| `ga_comprehensive` (`IOCG_Final`) | 0.875 [0.766, 0.948] | 60.0% | 0.901 [0.765, 0.953] | 0.773 [0.697, 0.850] | 0.953 [0.886, 0.972] |
| `ga_consistent` (`IOCG_C`) | 0.779 [0.659, 0.905] | 36.0% | 0.752 [0.612, 0.895] | 0.932 [0.894, 0.974] | 0.827 [0.627, 0.877] |
| `low_risk_only` (LR, 5 fam) | 0.749 [0.706, 0.813] | 4.0% | 0.517 [0.378, 0.785] | 0.304 [0.273, 0.368] | 0.395 [0.375, 0.464] |

Key conclusions:
- **Overlapping CIs**: All top models' 95% block-bootstrap CIs overlap (`n = 25` deposits in `8` positive blocks); no winner is declared.
- **LR neighbour interpolation & instability**: LR's high pooled spatial-CV scores are largely neighbour interpolation within districts—under a `50 km` exclusion buffer (where LR folds train on only `4–18` positives) `no_high_risk` drops from `0.933` to `0.636`, and LR does not transfer across districts (`LODO AUC 0.162–0.547`). Standardized `no_high_risk` coefficients reach magnitudes up to `~12` with `7` of `14` sign flips on only `10–15` positives per district—unstable and consistent with overfitting/collinearity, not proof of geological differences. (Baseline LODO numbers reflect per-district performance of a fixed-weight score with no fitting, not transfer.)
- **Baseline stability & caveat**: The zero-tuning `baseline` is stable across buffered CV (`0.920`) and per-district checks (`0.800–0.975`), **but** its inputs are GA criterion layers and may embed deposit knowledge.
- **Disclosures**:
  - Equal baseline weights (`0.25` each) were set in [baseline_weights.yaml](config/baseline_weights.yaml) in `d022ea8` and `eps = 0.05` in `3fb70bf`, before any evaluation.
  - `no_high_risk` was selected as the headline regression variant *after* observing spatial CV results.
  - GA's `IOCG_C` shares direct input layers (`D3`, `S6`) with our features.

See [docs/validation.md](docs/validation.md) for deposit- vs block-level CIs, repeat variation, tie plateaus, the invalid random-split CV contrast, baseline ablations, district-level LR coefficients, and failure analysis, and [success_rate_curves.png](docs/figures/success_rate_curves.png) for the pooled success-rate curves.

## Quickstart & Runtime

**Docker is the supported way to build artifacts** on Linux/macOS because the PyPI `rasterio` manylinux wheel omits `OpenFileGDB` raster support (the `pipeline` image uses `ghcr.io/osgeo/gdal:ubuntu-small-3.9.2` with `rasterio` built against system GDAL).

Clean-clone Docker quickstart (4 steps, using shared named Docker volumes `geomine_data` and `geomine_artifacts`):

```bash
git clone https://github.com/Pallavikumarimdb/GeoMineAI.git && cd GeoMineAI
docker compose --profile pipeline run --rm pipeline
docker compose up --build
# Open http://localhost:8000

# To wipe volumes and start completely clean:
docker compose down -v
```

Native Python development (requires **GDAL >= 3.7 with `OpenFileGDB` raster support**—e.g. via conda/pixi `conda install gdal rasterio pyogrio` or OSGeo4W/conda-forge on Windows):

```bash
make setup
make test

# Run fast 5 km dev profile
make all-dev

# Run 2 km final profile
make all
```

- **Measured `make all` (`final`, 2 km) runtime**:
  - **Linux Docker container on named volumes** (`geomine_vol_data`, `geomine_vol_artifacts`): **`430.05s` (~7 min 10 s)** total cold run (`download: 0.18s` after initial fetch, `inventory: 52.61s`, `grid: 3.17s`, `labels: 4.72s`, `features: 92.77s`, `baseline: 2.02s`, `train: 221.91s`, `explain: 46.92s`, `evaluate: 4.62s`, `layers: 1.14s`).
  - **Linux Docker container on Windows bind mounts** (`./data`, `./artifacts`): **`2431.1s` (~40 min 31 s)** due to Docker Desktop Windows bind-mount I/O overhead on 42 GDB raster reads.
  - **Windows native (cached GDB extraction)**: `86.8s` (cold `features` extraction ~6 min).
- **Cross-platform reproducibility (Linux Docker vs Windows native)**: Verified bit-for-bit identical on `final` (`2 km`): `counts` (`total_cells=207,886`, `valid_cells=192,573`, `spatial_blocks=96`, `positive_cells=25`), `config_hash` (`2b683cb306f994d4`), `validation.headline`, `pooled`, `buffered_50km`, `lodo`, `cv_summary` (`max abs diff = 0.0`), `labels.parquet` (`exact match`), and `baseline_score` (`max abs diff = 0.0`).

## AI Mineral Analyst (Optional)

The `/ask` endpoint and Analyst UI panel use any OpenAI-compatible `/chat/completions` provider configured via `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` (see [.env.example](.env.example); default model fallback `gpt-4o-mini` when a key is provided). **The entire map, cell explanation, targets, and validation UI works without an LLM** — if no key/local URL is configured, `/ask` returns HTTP `503` (`analyst_unavailable`) and the rest of the app remains fully usable. See [docs/analyst.md](docs/analyst.md).

## Limitations & Next Week

- **Limitations**: Positive-unlabelled labels (`25` positive cells in `8` blocks across `2` districts); `0` = "no evidence" conflates true absence with missing survey coverage (tracked via `confidence` = data coverage); `logreg` does not transfer across districts; `baseline` inputs are GA criterion layers; latest live LLM eval (`20261130T032336Z`, `openrouter/free`, prompt `1.1.1`) passed `7/10` questions (re-run needed for prompt `1.2.1`).
- **Next week**: Run 3-repeat live LLM and held-out evaluations; add district-balanced target quotas to `/targets`; test spatial-regularized GAMs / PU bagging; cache per-family intermediate rasters.

## Documentation

- [Project Report](REPORT.md) & [Generated Report Numbers](docs/report_numbers.md)
- [Design Decisions](docs/decisions.md)
- [Data Inventory](docs/inventory.md)
- [Deposit Labels](docs/labels.md)
- [Feature Summary](docs/features.md)
- [Validation Report](docs/validation.md)
- [Artifacts Contract](docs/artifacts.md)
- [AI Analyst Architecture & Eval](docs/analyst.md)
- [AI Usage Log](AI_USAGE.md)
- [Demo Video Script](docs/video_script.md)
