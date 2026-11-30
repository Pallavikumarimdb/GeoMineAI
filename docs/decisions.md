# GeoMine Architectural & Geospatial Decisions

This document explains key geospatial and modelling choices in plain language.

## 1. Why GDA94 / Australian Albers (EPSG:3577)?
Source data from Geoscience Australia is in **GDA94 geographic coordinates (EPSG:4283)**, where units are degrees of longitude and latitude. A degree of longitude shrinks as you move away from the equator, so measuring distances or cell areas in degrees introduces distortion.
**EPSG:3577 (GDA94 / Australian Albers)** is a metric equal-area projection designed for Australia:
- Every grid cell has the exact same area in square metres ($m^2$).
- Euclidean distances (e.g. distance to faults, spatial CV block sizes $\ge 50\text{ km}$) are measured directly in metres.

## 2. GDAL / Rasterio Support for Esri File Geodatabase (`.gdb`) Rasters
Verified during Phase 0 setup on Windows:
- `rasterio==1.5.2` ships with **GDAL 3.12.2** (>= 3.7 required for `OpenFileGDB` raster support).
- `pyogrio==0.13.0` ships with **GDAL 3.12.4**.
No conda-forge/pixi or Docker workaround was needed; standard `uv sync --all-packages` wheels include GDAL 3.12.
In Phase 1, `rasterio` opened all 32 rasters in `IOCG_Input_Data.gdb` and all 10 rasters in `IOCG_Prospectivity.gdb` cleanly. `pyogrio.list_layers` reported `Permission denied` on both `.gdb` folders because:
1. `IOCG_Input_Data.gdb` contains **only 32 rasters** and zero vector layers (confirmed by `Metadata Statement180920.docx` and `IOCG_Input_Data.zip`, which has 32 TIFFs and 0 shapefiles); when OGR finds no vector layers in a `.gdb` directory, it falls through and tries to open the directory as a file (`EACCES`).
2. `IOCG_Prospectivity.gdb` contains 1 vector layer (`TISA_Investigation_Area`) stored with Esri's proprietary `.cdf` compression (`a00000040.gdbtable.cdf`), which `OpenFileGDB` cannot read. We read the identical `TISA_Investigation_Area.shp` directly from `IOCG_Prospectivity.zip` via `/vsizip/`.

## 3. Leakage Risk in Pre-Processed GA Input Layers
Scanning `Metadata Statement180920.docx` and `IOCG Assessment Criteria Table.xlsx` found **no** direct deposit/occurrence point layers in either GDB. `Metadata Statement180920.docx` (*Lineage*) states:
> *"Derivative products of the input datasets were developed for the assessment (e.g. buffered zones). Decisions concerning the development of these derivatives, such as the selection of buffer distances and assignment of cut-off values, were made subjectively based on the scientific judgement of the assessment team."*

Because `Metadata Statement180920.docx` does **not** state that known deposits were used to tune buffers/thresholds, we assign three risk tiers in `config/layers.yaml`:
- `high`: `S4`, `S5`, `T1a`, `T3` (ironstone / epigenetic alteration mapping closely tied to known mineralised districts).
- `possible`: buffered or cutoff-defined layers (`P1`, `P2a/b`, `S2`, `S3a/b`, `T1b*`, `T1c*`, `T2`, `D1a–c`, `D2a–d`).
- `low`: unbuffered regional/crustal/geophysical layers (`D3`, `S1b`, `P3`, `S6`, `P4`).

## 4. Shared Inputs Between `IOCG_C` and GeoMine Features
Per-pixel correlation confirmed that GA's consistent map (`IOCG_C*`) directly uses `IOCG_Input_Data.gdb` layers:
- `IOCG_C_D_norm == D3_norm_int / 1000` (`corr = 1.000000`, `max_abs_diff = 0.0`)
- `IOCG_C_S_norm ≈ S6_norm_int / 1000` (`corr = 0.997814`)
- `IOCG_C_P_norm` combines `P2a`, `P2b`, `P3`, `P4`; `IOCG_C_T_norm` combines `T1b*`, `T1c*`, `T2`.
Thus, comparing GeoMine against `IOCG_C` evaluates **feature weighting and combination**, not independent input data.

## 5. Family-Level Aggregation, Baseline Membership & Ablations
- **Multi-tier families**: `T1b` and `T1c` are virtually mutually exclusive (<0.001% overlap) and `P2` is nearly exclusive (0.6% overlap); `S3`, `D1`, `D2` overlap across buffer/abundance tiers. Exclusive families use sum of coverage fractions clipped to `[0, 1]`; nested/overlapping families use `max`.
- **Baseline membership (Phase 4)**: Uses the `0..1` coverage fraction directly rather than percentile rank (since binary rasters are up to 99.8% zeros, percentile ranks would collapse to ties), with geometric-mean floor `eps = 0.05` (so one absent component reduces rather than zeros out the score).
- **Phase 5 ablations**: (a) all 18 families, (b) without `leakage_risk=high` families (`S4, S5, T1a, T3`), (c) logistic regression on `leakage_risk=low` families only.
- **Phase 7 API Design Decision**: The FastAPI service's primary score is the transparent **baseline** (exact log-space decomposition from `explain_baseline.parquet`), with **`no_high_risk` logistic regression** (`explain_logreg.parquet`) as a secondary comparator. GA's scores (`ga_comprehensive_score`, `ga_consistent_score`) are read from `ga_baseline.parquet` only in a separate post-hoc comparison step, never inside any model.
- **Baseline Weights & `eps` Provenance**: `config/baseline_weights.yaml` was created in `d022ea8` (`weights=0.25` each, `eps=0.01`) and `eps` was updated to `0.05` in `3fb70bf` (Gate 1 edit #6, prior to any Phase 4/5 evaluation). Neither `weights` nor `eps` has changed since `3fb70bf`.
- **Per-Cell Explanation Math & Lift**:
  - **Baseline**: The exact log-space decomposition is at the **component level**: $\sum_k w_k \ln c_k = \ln(\text{score}/100)$ where $c_k = \max(\varepsilon, \bar{f}_k)$. Inside each component $k$, the component log-contribution $w_k \ln c_k$ is allocated to constituent families $j \in k$ proportionally to raw family score $f_j / \sum_{m \in k} f_m$ (or equally if $\sum_{m \in k} f_m = 0$), so $\sum_{j \in k} \text{alloc}_j = w_k \ln c_k$ and $\sum_j \text{alloc}_j = \ln(\text{score}/100)$.
  - **Logistic Regression**: Additive logit contributions $\text{contrib}_j = \beta_j \cdot z_j$ where $\sum_j \text{contrib}_j + \beta_0 = \text{logit}$.
  - **Lift (`top_drivers` & `limiting_factors`)**: For every family $j$, $\text{lift}_j = \text{contrib}_j - \text{median}(\text{contrib}_j)$ across all valid study-area cells. `top_drivers` are the families with the largest positive lifts; `limiting_factors` are the families with the most negative lifts.
- **Phase 8 Web Stack & Serving**:
  - **Stack**: Vite + React + TypeScript (strict) + Leaflet (`react-leaflet`) + plain CSS variables + `openapi-typescript` (generated from `docs/openapi.json`). Chosen for zero-runtime-bloat, strict type safety against the FastAPI OpenAPI contract, and full keyboard/a11y control without a heavy UI framework.
  - **Single-container serving**: Root `Dockerfile` builds `apps/web/dist` and serves it from FastAPI `StaticFiles` at `/` (`STATIC_DIR=/app/static`) on port `8000` so UI and API share one origin (no CORS in production).
  - **PNG overlays in `EPSG:3857` (not XYZ tiles)**: The study area is a single static `495x455` Web Mercator raster (`<= 1600 px` wide, ~150 KB per layer), so pre-rendered `EPSG:3857` PNGs with `ImageOverlay` align natively on Leaflet's Web Mercator canvas without tile-server infrastructure or ~4 km `EPSG:4326` latitude-stretching error.
  - **Analyst tool execution via `httpx.ASGITransport(app=app)` (`base_url="http://internal"`)**: The LLM analyst never reads `.parquet` or `.json` artifacts directly. Every tool call routes through the same FastAPI endpoints (`/cell`, `/explain`, `/targets`, `/compare`, `/meta`, `/places`, `/deposits`), enforcing identical coordinate validation, error schemas, and GA isolation as external clients, while recording endpoint, arguments, HTTP status, and duration.
