# GeoMine

Mineral prospectivity prototype for iron oxide copper-gold (IOCG) deposits in the **Tennant Creek to Mount Isa** region, northern Australia (`EPSG:3577`, Australian Albers).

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
    B --> E["evaluate (pooled CIs + validation.md)"]
    T --> E
    E --> X["explain (per-cell parquets + meta.json)"]
```

## Hard Rules & Leakage Guards

1. **GA maps are comparison-only**: `IOCG_Final*` and `IOCG_C*` from `IOCG_Prospectivity.gdb` are stored separately in `ga_baseline.parquet` and never joined into `features.parquet` (enforced by `assert_no_ga_baseline_columns` and `assert_layer_sources`).
2. **No deposit-derived features**: Deposit locations are used only for labels. High-risk geological mapping layers (`S4`, `S5`, `T1a`, `T3`) are evaluated in dedicated ablations.
3. **Spatial block CV only**: 3 repeats of 5-fold stratified `100 km` block cross-validation (`spatial_block_cv_splits`). Stratifying blocks by positive count uses deposit labels for fold assignment only (never for features, scaling, imputation, or fitting). All imputers and scalers are fitted on training folds only.
4. **Explicit nodata handling**: Input `0` means "no evidence" (not missing); GA float nodata (`3.4e38`) is masked before aggregation and guarded by `assert_no_extreme_values`.

## Validation Results (`final` 2 km profile: 192,573 valid cells, n = 25 positive cells)

Pooled within-fold percentile ranks across 5 `100 km` spatial blocks (Repeat 0 point estimates with `2000`-resample deposit-bootstrap 95% CIs; tie-aware fractional counting at cut-offs):

| Model | Pooled AUC [95% CI] | Capture@5% [95% CI] | Capture@10% [95% CI] | Capture@20% [95% CI] |
|---|---:|---:|---:|---:|
| `no_high_risk` (LR, 14 families) | 0.933 [0.905, 0.957] | 52.0% [32.0, 72.0] | 68.0% [52.0, 84.0] | 96.0% [88.0, 100.0] |
| `baseline` (equal-weight geometric mean) | 0.898 [0.822, 0.957] | 52.0% [32.0, 72.0] | 80.0% [64.0, 96.0] | 84.0% [68.0, 96.0] |
| `all_families` (LR, 18 families) | 0.894 [0.795, 0.969] | 64.0% [44.0, 84.0] | 76.0% [60.0, 92.0] | 88.0% [75.9, 100.0] |
| `ga_comprehensive` (`IOCG_Final`) | 0.875 [0.798, 0.935] | 40.0% [24.0, 60.0] | 60.0% [40.0, 80.0] | 80.0% [64.0, 96.0] |
| `ga_consistent` (`IOCG_C`) | 0.779 [0.705, 0.843] | 32.0% [16.0, 48.1] | 36.0% [16.0, 56.0] | 36.0% [16.0, 56.0] |
| `low_risk_only` (LR, 5 families) | 0.749 [0.717, 0.782] | 0.0% [0.0, 0.0] | 4.0% [0.0, 12.0] | 44.0% [24.0, 64.0] |

- **CI overlap**: With `n = 25` deposits across `8` positive blocks, all top models' 95% CIs overlap (`no_high_risk` block CI `[0.884, 0.959]` vs `baseline` `[0.792, 0.965]`, `all_families` `[0.729, 0.969]`, and `ga_comprehensive` `[0.766, 0.948]`), so **no winner is declared**.
- **Buffered CV & Cross-District Transfer**: Under a `50 km` exclusion buffer (and in Leave-One-District-Out transfer), supervised logistic regression drops sharply (`no_high_risk` buffered AUC `0.636`, LODO `0.162–0.350`) because nearby `100 km` blocks share district-level signatures, whereas the zero-tuning geometric-mean `baseline` stays stable (`0.920` buffered, `0.800–0.975` LODO).
- **Disclosures**:
  - `no_high_risk` was selected as the primary LR ablation *after* observing spatial CV results (specifically Fold 4 overfitting on `all_families`).
  - GA's `IOCG_C` shares direct input layers (`D3`, `S6`) with our features.
  - Equal baseline weights (`0.25` each) were set in [baseline_weights.yaml](config/baseline_weights.yaml) before any evaluation (initial scaffold commit `d022ea8`).

See [docs/validation.md](docs/validation.md) for repeat-to-repeat variation, tie-plateau diagnostics, the invalid random-split CV contrast, per-fold reliability flags, and failure analysis, and [success_rate_curves.png](docs/figures/success_rate_curves.png) for the pooled success-rate curves.

## Quickstart & Runtime

```bash
make setup
make test

# Run fast 5 km dev profile
make all-dev

# Run 2 km final profile
make all
```

- **Measured `make all` (`final`, 2 km) runtime**: `81.1s` (with cached GDB raster extraction; cold `features` extraction of all 42 rasters takes ~6 minutes).

## Documentation

- [Design Decisions](docs/decisions.md)
- [Data Inventory](docs/inventory.md)
- [Deposit Labels](docs/labels.md)
- [Feature Summary](docs/features.md)
- [Validation Report](docs/validation.md)
- [Artifacts Contract](docs/artifacts.md)
