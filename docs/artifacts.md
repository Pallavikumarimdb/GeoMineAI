# GeoMine Artifacts Contract

All pipeline outputs are written to `<artifacts_dir>/`:
- `artifacts_dev/` for the `dev` profile (`5 km` cells, 33,408 total / 31,024 valid cells)
- `artifacts/` for the `final` profile (`2 km` cells, 207,886 total / 192,573 valid cells)

The future FastAPI server (`apps/api`) should read these artifacts exclusively through the Pandera schemas in `geomine.contracts` and `meta.json`.

## 1. Core Tables (Keyed by `cell_id`)

| File | Schema (`geomine.contracts`) | Rows | Key Columns & Purpose |
|---|---|---|---|
| `grid.parquet` | `GridSchema` | All cells | `cell_id`, `row`, `col`, `x_m`, `y_m` (`EPSG:3577`), `lon`, `lat`, `area_m2`, `block_id` (`100 km`), `footprint_coverage`, `in_study_area` |
| `labels.parquet` | `LabelsSchema` | All cells | `cell_id`, `label` (`0`/`1`), `n_deposits` (positive-unlabelled: `0` = unlabelled) |
| `features.parquet` | `FeaturesSchema` | All cells | `cell_id` + 18 family columns (`S1..S6`, `D1..D3`, `P1..P4`, `T1a..T3`) in `[0, 1]`; `NaN` outside `in_study_area` |
| `coverage.parquet` | — | All cells | `cell_id`, `has_geology`, `has_geophysics`, `has_crustal`, `n_missing_families`, `coverage_flag` |
| `scores_baseline.parquet` | `BaselineScoresSchema` | All cells | `cell_id`, `baseline_score` (`[5.0, 100.0]`, `NaN` outside study area), `comp_source`, `comp_energy`, `comp_pathway`, `comp_deposition` |
| `scores_lr.parquet` | `LRScoresSchema` | Valid cells | `cell_id`, `score_all_families`, `score_no_high_risk`, `score_low_risk_only` (full-data probabilities in `[0, 1]`) |

## 2. Comparison Baseline (Isolated — Never Joined Into Features)

| File | Rows | Purpose |
|---|---|---|
| `ga_baseline.parquet` | All cells | Reprojected GA prospectivity outputs (`IOCG_Final*`, `IOCG_C*`) from `IOCG_Prospectivity.gdb`. Float nodata (`3.4e38`) masked to `NaN`. Comparison only. |

## 3. Validation, Explainability & Metadata

| File | Purpose |
|---|---|
| `fold_assignments.parquet` | `cell_id`, `block_id`, `fold` (`0..4`), `label` for valid cells (stratified `100 km` spatial block CV) |
| `cv_metrics.parquet` | Per-fold `auc`, `capture_5`, `capture_10`, `capture_20`, and `reliable` flag (`<5` positives marked `"not reliable"`) across 3 repeats |
| `cv_pooled.parquet` | Pooled within-fold-rank AUC and Capture@5/10/20% with 2000-resample deposit-bootstrap 95% CIs for all 3 repeats |
| `cv_summary.parquet` | Repeat-0 pooled headline metrics + 95% CIs + min/max range across the 3 repeats |
| `cv_random_contrast.parquet` | Random-split cell CV contrast (strictly labelled `NOT a valid headline metric`) |
| `score_distribution.parquet` | Per-model unique score count and largest tie plateau size/percentage |
| `lr_coefficients.parquet` | Standardized logistic regression coefficients and odds ratios per family and ablation |
| `explain_baseline.parquet` | Per-cell baseline score, percentile, 4 component scores, additive `ln_contrib_*` (`sum == ln(score/100)`), `top_3_drivers`, `coverage_flag`, `confidence`, and post-hoc GA scores |
| `explain_logreg.parquet` | Per-cell LR score, logit, intercept, percentile, 4 component scores, additive `contrib_*` (`sum + intercept == logit`), `top_3_drivers`, `coverage_flag`, `confidence`, and post-hoc GA scores |
| `success_rate_curves.png` | Pooled 0–100% success-rate curves with 95% deposit-bootstrap bands (also in `docs/figures/`) |
| `meta.json` | Machine-readable run summary: profile, CRS, config hash, cell/block/positive counts, CV summary, artifact list, and GA CC BY 4.0 attribution |
| `inventory.json` | Full GDB & Excel inventory metadata (generated during `geomine inventory`) |
