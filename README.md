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
    F --> T["train (spatial block CV, 3 ablations)"]
    L --> T
    B --> E[evaluate]
    T --> E
    E --> X["explain (coefficients + meta.json)"]
```

## Hard Rules & Leakage Guards

1. **GA maps are comparison-only**: `IOCG_Final*` and `IOCG_C*` from `IOCG_Prospectivity.gdb` are stored separately in `ga_baseline.parquet` and never joined into `features.parquet` (enforced by `assert_no_ga_baseline_columns` and `assert_layer_sources`).
2. **No deposit-derived features**: Deposit locations are used only for labels. High-risk geological mapping layers (`S4`, `S5`, `T1a`, `T3`) are evaluated in dedicated ablations.
3. **Spatial block CV only**: 5-fold stratified `100 km` block cross-validation (`spatial_block_cv_splits`). All imputers and scalers are fitted on training folds only.
4. **Explicit nodata handling**: Input `0` means "no evidence" (not missing); GA float nodata (`3.4e38`) is masked before aggregation and guarded by `assert_no_extreme_values`.

## Results (`final` 2 km profile: 192,573 valid cells, 25 positive cells)

Mean ± std across 5 held-out `100 km` spatial block folds:

| Model | Spatial CV AUC | Capture@5% | Capture@10% | Capture@20% |
|---|---:|---:|---:|---:|
| `no_high_risk` (LR, 14 families) | **0.901 ± 0.086** | 48.7% | 56.7% | **90.0%** |
| `baseline` (equal-weight geometric mean) | 0.888 ± 0.048 | 36.0% | **61.3%** | 88.0% |
| `ga_comprehensive` (`IOCG_Final`) | 0.864 ± 0.063 | 34.0% | 36.0% | 81.3% |
| `all_families` (LR, 18 families) | 0.777 ± 0.382 | **52.7%** | 56.7% | 78.0% |
| `ga_consistent` (`IOCG_C`) | 0.750 ± 0.227 | 40.0% | 40.0% | 44.0% |
| `low_risk_only` (LR, 5 families) | 0.726 ± 0.065 | 4.0% | 4.0% | 8.0% |

> **Key takeaway**: Removing the 4 high-leakage-risk alteration/ironstone layers (`S4`, `S5`, `T1a`, `T3`) prevents Fold 4 overfitting (where `all_families` drops to AUC 0.097) and yields the strongest generalisation (AUC `0.901`, Capture@20% `90.0%`), while the zero-tuning geometric-mean `baseline` (`0.888 ± 0.048`) outperforms both GA maps with the lowest variance.

## Quickstart

```bash
make setup
make test

# Run fast 5 km dev profile
uv run geomine all --profile dev

# Run 2 km final profile
uv run geomine all --profile final
```

## Documentation

- [Design Decisions](docs/decisions.md)
- [Data Inventory](docs/inventory.md)
- [Deposit Labels](docs/labels.md)
- [Feature Summary](docs/features.md)
- [Artifacts Contract](docs/artifacts.md)
