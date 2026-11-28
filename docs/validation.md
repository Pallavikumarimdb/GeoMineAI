# GeoMine Validation Report (`final`, 2000 m)

## 1. Pooled Spatial Block CV Summary (Headline)

Evaluated on pooled within-fold percentile ranks across 5 `100 km` spatial blocks (`n = 25` positive cells, `2000` deposit-bootstrap resamples for 95% CIs). Folds are stratified by positive count per block, which uses deposit labels for fold assignment only (never for features, scaling, imputation, or model fitting).

**CI overlap note**: All top models' 95% deposit-bootstrap AUC CIs overlap (e.g. `no_high_risk` [0.905, 0.957] vs `baseline` [0.822, 0.957]); no winner is declared.

**Disclosures**:
- The `no_high_risk` ablation was selected as primary *after* observing spatial CV results (specifically Fold 4 overfitting on `all_families`).
- GA's `IOCG_C` shares direct input layers (`D3`, `S6`) with our features.
- Equal baseline weights (`0.25` each) were set in `config/baseline_weights.yaml` before any evaluation (initial scaffold commit `d022ea8`).

| Model | AUC [95% CI] | Capture@5% [95% CI] | Capture@10% [95% CI] | Capture@20% [95% CI] |
|---|---:|---:|---:|---:|
| `no_high_risk` | 0.933 [0.905, 0.957] | 52.0% [32.0, 72.0] | 68.0% [52.0, 84.0] | 96.0% [88.0, 100.0] |
| `baseline` | 0.898 [0.822, 0.957] | 52.0% [32.0, 72.0] | 80.0% [64.0, 96.0] | 84.0% [68.0, 96.0] |
| `all_families` | 0.894 [0.795, 0.969] | 64.0% [44.0, 84.0] | 76.0% [60.0, 92.0] | 88.0% [75.9, 100.0] |
| `ga_comprehensive` | 0.875 [0.798, 0.935] | 40.0% [24.0, 60.0] | 60.0% [40.0, 80.0] | 80.0% [64.0, 96.0] |
| `ga_consistent` | 0.779 [0.705, 0.843] | 32.0% [16.0, 48.1] | 36.0% [16.0, 56.0] | 36.0% [16.0, 56.0] |
| `low_risk_only` | 0.749 [0.717, 0.782] | 0.0% [0.0, 0.0] | 4.0% [0.0, 12.0] | 44.0% [24.0, 64.0] |

## 2. Repeat-to-Repeat Variation (3 Block-Assignment Seeds: 42, 123, 456)

| Model | Rep 0 AUC | Rep 1 AUC | Rep 2 AUC | Rep 0 Cap@10% | Rep 1 Cap@10% | Rep 2 Cap@10% |
|---|---:|---:|---:|---:|---:|---:|
| `all_families` | 0.894 | 0.877 | 0.871 | 76.0% | 76.0% | 76.0% |
| `baseline` | 0.898 | 0.899 | 0.901 | 80.0% | 72.0% | 60.0% |
| `ga_comprehensive` | 0.875 | 0.881 | 0.880 | 60.0% | 56.0% | 52.0% |
| `ga_consistent` | 0.779 | 0.793 | 0.807 | 36.0% | 36.0% | 36.0% |
| `low_risk_only` | 0.749 | 0.707 | 0.732 | 4.0% | 4.0% | 4.0% |
| `no_high_risk` | 0.933 | 0.924 | 0.812 | 68.0% | 72.0% | 76.0% |

## 3. Score Distribution & Tie Plateaus

| Model | Unique Scores | Largest Tie Plateau (cells) | Largest Plateau (%) |
|---|---:|---:|---:|
| `all_families` | 72,581 | 694 | 0.36% |
| `no_high_risk` | 71,280 | 694 | 0.36% |
| `low_risk_only` | 28,797 | 694 | 0.36% |
| `baseline` | 69,186 | 818 | 0.42% |
| `ga_comprehensive` | 77,675 | 694 | 0.36% |
| `ga_consistent` | 44,258 | 694 | 0.36% |

## 4. Random-Split CV Contrast (NOT a valid headline metric)

Random cell-level splitting leaks spatially autocorrelated neighbours:

| Model | Random-CV AUC [95% CI] | Random Cap@5% | Random Cap@10% | Random Cap@20% |
|---|---:|---:|---:|---:|
| `no_high_risk` | 0.941 [0.911, 0.965] | 64.0% | 80.0% | 92.0% |
| `all_families` | 0.897 [0.816, 0.969] | 68.0% | 80.0% | 88.0% |

## 5. Per-Fold Diagnostics (Repeat 0)

| Model | Fold | Positives | Reliability | Fold AUC | Fold Cap@10% |
|---|---:|---:|---|---:|---:|
| `all_families` | 0 | 10 | ok | 0.935 | 70.0% |
| `all_families` | 1 | 5 | ok | 0.971 | 100.0% |
| `all_families` | 2 | 5 | ok | 0.985 | 100.0% |
| `all_families` | 3 | 3 | not reliable (<5 positives) | 0.931 | 66.7% |
| `all_families` | 4 | 2 | not reliable (<5 positives) | 0.209 | 0.0% |
| `no_high_risk` | 0 | 10 | ok | 0.947 | 70.0% |
| `no_high_risk` | 1 | 5 | ok | 0.970 | 80.0% |
| `no_high_risk` | 2 | 5 | ok | 0.951 | 100.0% |
| `no_high_risk` | 3 | 3 | not reliable (<5 positives) | 0.904 | 33.3% |
| `no_high_risk` | 4 | 2 | not reliable (<5 positives) | 0.764 | 0.0% |
| `low_risk_only` | 0 | 10 | ok | 0.710 | 0.0% |
| `low_risk_only` | 1 | 5 | ok | 0.770 | 20.0% |
| `low_risk_only` | 2 | 5 | ok | 0.824 | 0.0% |
| `low_risk_only` | 3 | 3 | not reliable (<5 positives) | 0.676 | 0.0% |
| `low_risk_only` | 4 | 2 | not reliable (<5 positives) | 0.816 | 0.0% |
| `baseline` | 0 | 10 | ok | 0.925 | 80.0% |
| `baseline` | 1 | 5 | ok | 0.811 | 80.0% |
| `baseline` | 2 | 5 | ok | 0.918 | 80.0% |
| `baseline` | 3 | 3 | not reliable (<5 positives) | 0.896 | 66.7% |
| `baseline` | 4 | 2 | not reliable (<5 positives) | 0.936 | 100.0% |
| `ga_comprehensive` | 0 | 10 | ok | 0.917 | 80.0% |
| `ga_comprehensive` | 1 | 5 | ok | 0.771 | 20.0% |
| `ga_comprehensive` | 2 | 5 | ok | 0.887 | 80.0% |
| `ga_comprehensive` | 3 | 3 | not reliable (<5 positives) | 0.842 | 0.0% |
| `ga_comprehensive` | 4 | 2 | not reliable (<5 positives) | 0.946 | 100.0% |
| `ga_consistent` | 0 | 10 | ok | 0.779 | 20.0% |
| `ga_consistent` | 1 | 5 | ok | 0.888 | 60.0% |
| `ga_consistent` | 2 | 5 | ok | 0.713 | 20.0% |
| `ga_consistent` | 3 | 3 | not reliable (<5 positives) | 0.993 | 100.0% |
| `ga_consistent` | 4 | 2 | not reliable (<5 positives) | 0.353 | 0.0% |

## 6. Failure Analysis (Positives Ranking in Bottom 50%)

Total positive deposits ranking below the 50th percentile under `baseline` or `no_high_risk` LR: **1**.

| Deposit | Type | District | Cell ID | Block | Baseline %ile | LR %ile | Coverage | Active Families |
|---|---|---|---|---|---:|---:|---|---|
| Kalman | Ernest Henry-type copper-gold | Mount Isa / Cloncurry | `c_392_371` | `b_8_-23` | 29.4% | 94.3% | `geophysics|crustal_model` | S6=1.00, D3=0.32, P3=0.45 |
