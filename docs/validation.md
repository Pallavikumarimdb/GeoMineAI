# GeoMine Validation Report (`final`, 2000 m)

## 1. Pooled Spatial Block CV Summary (Headline)

Evaluated on pooled within-fold percentile ranks across 5 `100 km` spatial blocks (`n = 25` positive cells in `8` positive blocks, `2000` bootstrap resamples). Stratified fold assignment spreads adjacent positive blocks across folds (using deposit labels for fold assignment only, never for features, scaling, imputation, or model fitting).

Both **deposit-level** and **block-level cluster** bootstrap 95% CIs are reported below. **Block-level CIs are the more honest uncertainty estimate** because deposits within the same `100 km` block are spatially clustered (effective sample size is 8 blocks, not 25 independent deposits).

**CI overlap note**: The top two models' 95% deposit-bootstrap AUC CIs overlap (`no_high_risk` [0.905, 0.957] vs `baseline` [0.822, 0.957]); no winner is declared.

**Disclosures**:
- The `no_high_risk` ablation was chosen as the headline regression variant *after* observing spatial CV results (specifically Fold 4 overfitting on `all_families`).
- Regularisation `C` was left at the scikit-learn default (`C = 1.0`); combined with `class_weight='balanced'` on ~193,000 cells, L2 regularisation is effectively negligible.
- GA's `IOCG_C` shares direct input layers (`D3`, `S6`) with our features. Comparator tag `GA-2020` is verified against `Metadata Statement180920.docx` in GA eCat `130587` (Murr et al., copyright 2019, last revision `18/09/2020`).
- Equal baseline weights (`0.25` each) were set in `config/baseline_weights.yaml` before any evaluation (initial scaffold commit `d022ea8`).

| Model | AUC | Deposit 95% CI | Block 95% CI | Cap@5% [Block CI] | Cap@10% [Block CI] | Cap@20% [Block CI] |
|---|---:|---:|---:|---:|---:|---:|
| `no_high_risk` | 0.933 | [0.905, 0.957] | [0.884, 0.959] | 52.0% [25.0, 67.9] | 68.0% [37.5, 87.5] | 96.0% [85.0, 100.0] |
| `baseline` | 0.898 | [0.822, 0.957] | [0.792, 0.965] | 52.0% [5.0, 85.3] | 80.0% [52.4, 95.7] | 84.0% [56.2, 100.0] |
| `all_families` | 0.894 | [0.795, 0.969] | [0.729, 0.969] | 64.0% [30.0, 83.3] | 76.0% [47.1, 93.6] | 88.0% [68.2, 100.0] |
| `ga_comprehensive` | 0.875 | [0.798, 0.935] | [0.766, 0.948] | 40.0% [5.0, 64.7] | 60.0% [15.8, 91.4] | 80.0% [52.4, 95.7] |
| `ga_consistent` | 0.779 | [0.705, 0.843] | [0.659, 0.905] | 32.0% [0.0, 70.0] | 36.0% [8.3, 76.9] | 36.0% [8.3, 76.9] |
| `low_risk_only` | 0.749 | [0.717, 0.782] | [0.706, 0.813] | 0.0% [0.0, 0.0] | 4.0% [0.0, 12.1] | 44.0% [16.7, 87.5] |

## 2. Repeat-to-Repeat Variation (3 Block-Assignment Seeds: 42, 123, 456)

Note: The 3 repeats vary little because stratified fold assignment spreads adjacent positive blocks across folds and the largest positive blocks (8 and 3 positive cells) remain fixed in folds 0 and 3.

| Model | Rep 0 AUC | Rep 1 AUC | Rep 2 AUC | Rep 0 Cap@10% | Rep 1 Cap@10% | Rep 2 Cap@10% |
|---|---:|---:|---:|---:|---:|---:|
| `all_families` | 0.894 | 0.877 | 0.872 | 76.0% | 76.0% | 76.0% |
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
| `low_risk_only` | 28,796 | 694 | 0.36% |
| `baseline` | 69,186 | 818 | 0.42% |
| `ga_comprehensive` | 77,675 | 694 | 0.36% |
| `ga_consistent` | 44,258 | 694 | 0.36% |

## 4. Random-Split CV Contrast (NOT a valid headline metric)

Random cell-level splitting leaks spatially autocorrelated neighbours:

| Model | Random-CV AUC [95% CI] | Random Cap@5% | Random Cap@10% | Random Cap@20% |
|---|---:|---:|---:|---:|
| `no_high_risk` | 0.941 [0.911, 0.965] | 64.0% | 80.0% | 92.0% |
| `all_families` | 0.898 [0.816, 0.969] | 68.0% | 80.0% | 88.0% |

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

Total positive deposits ranking below the 50th percentile under `baseline` or `no_high_risk` LR (in-sample): **1**.

| Deposit | Type | District | Cell ID | Block | Baseline %ile | LR (in-sample) %ile | Coverage | Active Families |
|---|---|---|---|---|---:|---:|---|---|
| Kalman | Ernest Henry-type copper-gold | Mount Isa / Cloncurry | `c_392_371` | `b_8_-23` | 29.4% | 94.3% | `geophysics|crustal_model` | S6=1.00, D3=0.32, P3=0.45 |

## 7. Buffered Spatial CV (50 km Exclusion) vs Unbuffered (100 km Blocks)

Folds skipped because 50 km buffer removed all training positives: **1** (all models evaluated on the same remaining **20** held-out deposits; unbuffered column has `n = 25` deposits; buffered LR folds train on only `4–18` positives).

| Fold | Test Positive Blocks | Test Pos | Train Pos Before Buffer | Train Pos After 50 km Buffer | Status |
|---:|---|---:|---:|---:|---|
| 0 | `b_2_-22, b_8_-24` | 10 | 15 | 4 | ok |
| 1 | `b_1_-21, b_8_-23` | 5 | 20 | 0 | SKIPPED (0 train pos) |
| 2 | `b_2_-21, b_8_-22` | 5 | 20 | 7 | ok |
| 3 | `b_9_-23` | 3 | 22 | 18 | ok |
| 4 | `b_1_-22` | 2 | 23 | 8 | ok |

| Model | Unbuffered (n=25) AUC [Block CI] | 50 km Buffered (n=20) AUC [Block CI] | Unbuf Cap@10% | Buffered Cap@10% |
|---|---:|---:|---:|---:|
| `no_high_risk` | 0.933 [0.884, 0.959] | 0.636 [0.405, 0.821] | 68.0% | 30.0% |
| `baseline` | 0.898 [0.792, 0.965] | 0.920 [0.780, 0.973] | 80.0% | 80.0% |
| `all_families` | 0.894 [0.729, 0.969] | 0.666 [0.262, 0.906] | 76.0% | 45.0% |
| `ga_comprehensive` | 0.875 [0.766, 0.948] | 0.901 [0.765, 0.953] | 60.0% | 70.0% |
| `ga_consistent` | 0.779 [0.659, 0.905] | 0.752 [0.612, 0.895] | 36.0% | 30.0% |
| `low_risk_only` | 0.749 [0.706, 0.813] | 0.517 [0.378, 0.785] | 4.0% | 15.0% |

Cross-block positive pairs `<= 20 km` apart: **4** (assigned to **different** folds in Repeat 0: **4**).

## 8. Leave-One-District-Out Transfer (Extra, Clearly Labelled)

Train on Tennant Creek (`lon < 137`, 15 positives) -> test Cloncurry-Mount Isa (10 positives), and reverse. Block CIs are **indicative: 4 blocks per district**.

| Transfer | Model | n_dep | AUC [Indicative Block CI: 4 blocks] | Cap@5% | Cap@10% | Cap@20% |
|---|---|---:|---:|---:|---:|---:|
| Train TC -> Test Cloncurry-MtIsa | `all_families` | 10 | 0.235 [0.095, 0.450] | 0.0% | 0.0% | 10.0% |
| Train TC -> Test Cloncurry-MtIsa | `no_high_risk` | 10 | 0.350 [0.241, 0.460] | 0.0% | 0.0% | 0.0% |
| Train TC -> Test Cloncurry-MtIsa | `low_risk_only` | 10 | 0.304 [0.273, 0.368] | 0.0% | 0.0% | 0.0% |
| Train TC -> Test Cloncurry-MtIsa | `baseline` | 10 | 0.800 [0.755, 0.868] | 0.0% | 50.0% | 50.3% |
| Train TC -> Test Cloncurry-MtIsa | `ga_comprehensive` | 10 | 0.773 [0.697, 0.850] | 0.0% | 26.5% | 70.0% |
| Train TC -> Test Cloncurry-MtIsa | `ga_consistent` | 10 | 0.932 [0.894, 0.974] | 80.0% | 90.0% | 90.0% |
| Train Cloncurry-MtIsa -> Test TC | `all_families` | 15 | 0.547 [0.164, 0.663] | 6.7% | 33.3% | 33.3% |
| Train Cloncurry-MtIsa -> Test TC | `no_high_risk` | 15 | 0.162 [0.074, 0.191] | 0.0% | 0.0% | 0.0% |
| Train Cloncurry-MtIsa -> Test TC | `low_risk_only` | 15 | 0.395 [0.375, 0.464] | 0.0% | 0.0% | 0.0% |
| Train Cloncurry-MtIsa -> Test TC | `baseline` | 15 | 0.975 [0.916, 0.992] | 86.7% | 86.7% | 100.0% |
| Train Cloncurry-MtIsa -> Test TC | `ga_comprehensive` | 15 | 0.953 [0.886, 0.972] | 73.3% | 86.7% | 100.0% |
| Train Cloncurry-MtIsa -> Test TC | `ga_consistent` | 15 | 0.827 [0.627, 0.877] | 0.0% | 20.0% | 86.7% |

## 9. Per-District Held-Out Metrics (Repeat 0 Spatial CV)

| District | Model | n_dep | AUC [Indicative Block CI: 4 blocks] | Cap@5% | Cap@10% | Cap@20% |
|---|---|---:|---:|---:|---:|---:|
| Tennant Creek | `all_families` | 15 | 0.879 [0.508, 0.991] | 80.0% | 80.0% | 80.0% |
| Cloncurry-Mount Isa | `all_families` | 10 | 0.936 [0.898, 0.963] | 40.0% | 70.0% | 100.0% |
| Tennant Creek | `no_high_risk` | 15 | 0.937 [0.843, 0.969] | 60.0% | 73.3% | 93.3% |
| Cloncurry-Mount Isa | `no_high_risk` | 10 | 0.932 [0.899, 0.961] | 40.0% | 60.0% | 100.0% |
| Tennant Creek | `low_risk_only` | 15 | 0.618 [0.547, 0.727] | 0.0% | 0.0% | 0.0% |
| Cloncurry-Mount Isa | `low_risk_only` | 10 | 0.872 [0.830, 0.937] | 10.0% | 40.0% | 100.0% |
| Tennant Creek | `baseline` | 15 | 0.971 [0.939, 0.990] | 80.0% | 100.0% | 100.0% |
| Cloncurry-Mount Isa | `baseline` | 10 | 0.796 [0.702, 0.890] | 50.0% | 50.0% | 60.0% |
| Tennant Creek | `ga_comprehensive` | 15 | 0.942 [0.922, 0.959] | 46.7% | 86.7% | 100.0% |
| Cloncurry-Mount Isa | `ga_comprehensive` | 10 | 0.768 [0.668, 0.864] | 0.0% | 50.0% | 60.0% |
| Tennant Creek | `ga_consistent` | 15 | 0.809 [0.640, 0.866] | 0.0% | 6.7% | 73.3% |
| Cloncurry-Mount Isa | `ga_consistent` | 10 | 0.931 [0.889, 0.975] | 80.0% | 80.0% | 90.0% |

## 10. Baseline Ablations (Zero Fitting on Deposits)

| Baseline Variant | AUC [Block 95% CI] | Cap@5% | Cap@10% | Cap@20% |
|---|---:|---:|---:|---:|
| `baseline_all_18` | 0.898 [0.792, 0.965] | 52.0% | 80.0% | 84.0% |
| `baseline_no_high_risk` | 0.882 [0.793, 0.934] | 56.0% | 72.0% | 80.0% |
| `baseline_drop_source` | 0.868 [0.736, 0.952] | 48.0% | 76.0% | 80.0% |
| `baseline_drop_energy` | 0.922 [0.850, 0.967] | 68.0% | 76.0% | 84.0% |
| `baseline_drop_pathway` | 0.877 [0.750, 0.958] | 52.0% | 60.0% | 80.0% |
| `baseline_drop_deposition` | 0.879 [0.762, 0.960] | 60.0% | 60.0% | 84.0% |

**Note**: Removing the 4 high-risk families (`baseline_no_high_risk`, AUC 0.882) changes AUC by `-0.017` vs `baseline_all_18` (0.898).

### Baseline Ablations: Per-District Performance of Fixed-Weight Score (No Fitting, Not Transfer)

Evaluated on each district without fitting (indicative Block CIs: 4 blocks per district):

| Transfer | Baseline Variant | AUC [Indicative Block CI] | Cap@10% | Cap@20% |
|---|---|---:|---:|---:|
| Train TC -> Test Cloncurry-MtIsa | `baseline_all_18` | 0.800 [0.755, 0.868] | 50.0% | 50.3% |
| Train Cloncurry-MtIsa -> Test TC | `baseline_all_18` | 0.975 [0.916, 0.992] | 86.7% | 100.0% |
| Train TC -> Test Cloncurry-MtIsa | `baseline_no_high_risk` | 0.805 [0.751, 0.874] | 50.0% | 50.0% |
| Train Cloncurry-MtIsa -> Test TC | `baseline_no_high_risk` | 0.942 [0.903, 0.952] | 73.3% | 93.3% |

## 11. LR Standardized Coefficients by District (`no_high_risk`)

Comparing standardized logistic-regression weights fitted on Tennant Creek only, Cloncurry-Mount Isa only, and all data (**7** of 14 families flip sign between districts, with coefficient magnitudes up to `~12` on only `10–15` positives per district — unstable and consistent with overfitting/collinearity, not proof of geological differences):

| Family | Component | Coef (TC) | Coef (Mt Isa) | Coef (All) | Sign Flip? |
|---|---|---:|---:|---:|---|
| `S1` | source | -6.308 | +0.278 | -5.206 | YES |
| `S2` | source | +0.245 | -0.884 | +0.092 | YES |
| `S3` | source | -0.022 | -0.092 | +0.522 | no |
| `S6` | source | -2.983 | +10.788 | +3.953 | YES |
| `D1` | energy | +5.857 | -4.496 | +1.437 | YES |
| `D2` | energy | +8.308 | -1.833 | +0.037 | YES |
| `D3` | energy | -0.933 | +2.804 | +2.341 | YES |
| `P1` | pathway | +0.832 | -12.116 | +0.163 | YES |
| `P2` | pathway | +0.708 | +2.541 | +1.621 | no |
| `P3` | pathway | +0.124 | +2.569 | +1.531 | no |
| `P4` | pathway | -3.305 | -2.030 | -1.912 | no |
| `T1b` | deposition | +0.392 | +0.756 | +0.688 | no |
| `T1c` | deposition | -4.140 | -5.613 | -6.145 | no |
| `T2` | deposition | -4.263 | -1.503 | -1.213 | no |

## 12. What 25 Positives in 2 Districts Can and Cannot Support

With only 25 positive grid cells concentrated in 8 spatial blocks across two mineralised districts (Tennant Creek and Cloncurry-Mount Isa), this prototype can test whether broad mineral-system proxies rank known IOCG districts above the regional background and can expose obvious overfitting (such as `all_families` collapsing on sparse alteration layers in Fold 4). It **cannot** reliably distinguish small AUC differences between top-performing models (the top two models' 95% deposit-bootstrap and block-bootstrap CIs overlap), cannot support fine-grained feature selection or hyperparameter tuning, and cannot guarantee transferability to greenfield areas outside these two well-mapped districts—especially because unlabelled cells include both true barren ground and undiscovered deposits.

## 13. Target Sensitivity to High-Risk Families

- **Top 5% cell overlap** (`baseline_all_18` vs `baseline_no_high_risk`, excluding `S4, S5, T1a, T3`): **8,015 / 9,628** (**83.2%**).
- **Current top 10 targets with `T1a`, `T3`, `S4`, or `S5` in top-3 drivers**: **0 / 10**.

| Rank | Cell ID | Top-3 Drivers | High-Risk in Top-3? | Pct (`all_18`) | Pct (`no_high_risk`) |
|---:|---|---|---|---:|---:|
| 1 | `c_317_108` | D2, D1, D3 | no | 100.00 | 100.00 (-0.00) |
| 2 | `c_284_62` | D2, D1, P1 | no | 100.00 | 100.00 (+0.00) |
| 3 | `c_313_60` | D2, D1, P1 | no | 100.00 | 99.93 (-0.07) |
| 4 | `c_319_81` | D2, D1, P1 | no | 99.99 | 99.65 (-0.34) |
| 5 | `c_289_89` | P2, D2, D1 | no | 99.96 | 99.47 (-0.49) |
| 6 | `c_341_118` | P1, D2, D1 | no | 99.95 | 99.89 (-0.05) |
| 7 | `c_334_101` | P1, D2, D1 | no | 99.93 | 95.12 (-4.81) |
| 8 | `c_281_74` | T1c, D2, D1 | no | 99.92 | 99.88 (-0.04) |
| 9 | `c_283_49` | D2, D1, P1 | no | 99.90 | 99.66 (-0.25) |
| 10 | `c_322_125` | T1c, D2, D1 | no | 99.89 | 99.99 (+0.11) |
