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

## 3. Leakage Risk in Pre-Processed GA Input Layers (`leakage_risk: possible`)
Scanning `Metadata Statement180920.docx` and `IOCG Assessment Criteria Table.xlsx` found **no** direct deposit/occurrence point layers in either GDB. However, `Metadata Statement180920.docx` (Lineage) states:
> *"Derivative products of the input datasets were developed for the assessment (e.g. buffered zones). Decisions concerning the development of these derivatives, such as the selection of buffer distances and assignment of cut-off values, were made subjectively based on the scientific judgement of the assessment team."*

Accordingly, layers with pre-selected buffer distances (`S2`, `S3a/b`, `S5`, `D1a-c`, `D2a-d`, `P1`, `P2a/b`, `T2`) or 3D inversion susceptibility/density cutoffs (`T1b1-4`, `T1c1-4`) are flagged `leakage_risk: possible` in `config/layers.yaml` because expert-chosen buffers/cutoffs may implicitly reflect knowledge of known deposit distributions. Unbuffered geological/geophysical layers (`S1b`, `S4`, `S6`, `D3`, `P3`, `P4`, `T1a`, `T3`) are flagged `leakage_risk: low`.

## 4. Family-Level Feature Aggregation (Phase 3 Design)
Multi-tier criterion families (`S3`, `D1`, `D2`, `P2`, `T1b`, `T1c`) are aggregated at the **family level** (per-cell max across tiers within a family, yielding ~19 family-level features) so that no mineral-system component is dominated by a single multi-tier criterion. Verification on the raw rasters showed `T1b` and `T1c` are virtually mutually exclusive (<0.001% overlap), `P2` is nearly mutually exclusive (0.6% overlap), and `S3`, `D1`, `D2` overlap across buffer/abundance tiers.
