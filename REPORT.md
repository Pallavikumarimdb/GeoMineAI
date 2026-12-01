# GeoMine: Reproducible IOCG Mineral Prospectivity & Grounded AI Analyst

**Track:** Software · **Study Area:** Tennant Creek – Mount Isa, Northern Australia (`EPSG:3577`) · **Data:** Geoscience Australia (CC BY 4.0)

---

## 1. Data Inventory

GeoMine ingests two Geoscience Australia (GA) packages: `130587_00_1.zip` (Tennant Creek – Mount Isa IOCG prospectivity) and `149917_01_1.xlsx` (Australian Mineral Deposit Compilation, 1,094 rows). `IOCG_Input_Data.gdb` is a **raster-only** File Geodatabase containing **32 input rasters** across 18 mineral-system families (`S1`–`S6`, `D1`–`D3`, `P1`–`P4`, `T1a`–`T3`) plus `Blank_raster` (footprint mask). `IOCG_Prospectivity.gdb` contains **10 GA baseline output rasters** (`IOCG_Final*` and `IOCG_C*`), strictly isolated in `ga_baseline.parquet` for comparison only. Native rasters are in `EPSG:4283` at `0.000833°` (~90 m). Inside the footprint, `0` encodes **"no evidence"** (not missing data), while GA float nodata (`3.4e38`) is masked before aggregation.

---

## 2. Labels

Deposit labels come exclusively from the `Australia` sheet of `149917_01_1.xlsx`, filtered to `Principal deposit type` in `{Tennant Creek-type copper-gold, Ernest Henry-type copper-gold}` (no widening):

| Filter Step | Count | Notes |
|---|---:|---|
| Total rows in `Australia` sheet | 1,094 | National mineral deposit compilation |
| Inside `Blank_raster` footprint | 113 | 85 other-type deposits excluded |
| `Principal deposit type` filter | 28 | 18 Tennant Creek-type, 10 Ernest Henry-type |
| Snapped to valid `in_study_area` cells | 28 | 17 in Tennant Creek, 11 in Cloncurry–Mount Isa |
| Deduplicated positive grid cells (`2 km`) | **25** | Across **8** spatial blocks (`100 km`) and **2** districts |
| Sensitivity (including `Deposit type 2/3`) | 29 | Adds Mount Colin (`Skarn copper` primary) |

---

## 3. Method & Leakage Guards

- **Grid (`2 km` final, `5 km` dev)**: Reprojected to `EPSG:3577` (Australian Albers) with `2,000 m` cells (`207,886` total; **`192,573`** valid in study area) and `100 km` spatial blocks (`96` blocks). `2 km` keeps feature extraction and spatial CV tractable while aligning deposit snapping within `~1 km`.
- **Features**: 32 input rasters are aggregated into **18 family-level features** (`max`, `sum_clip`, or `passthrough`) across four mineral-system components (`Source`, `Energy`, `Pathway`, `Deposition`) and three evidence bases (`geology_mapping`, `geophysics`, `crustal_model`).
- **Baseline**: Zero-tuning weighted geometric mean `score = 100 * prod_k (c_k + eps)^{w_k}` with equal weights `w_k = 0.25` (committed in `d022ea8`) and `eps = 0.05` (committed in `3fb70bf`), both frozen **before** any evaluation run.
- **Logistic Regression (`logreg`) & PU Handling**: Positive-unlabelled (PU) comparator (`no_high_risk`, the headline regression variant with 14 families excluding high-leakage `S4`, `S5`, `T1a`, `T3`) fitted with class-balanced L2 logistic regression inside training folds only (`C` left at scikit-learn default `1.0`; with `class_weight="balanced"` on ~193,000 cells, regularisation is effectively negligible). Its output is **an uncalibrated model index trained on positive-unlabelled data, NOT a probability**.
- **Spatial CV & Leakage Enforcement**: 3 repeats of 5-fold stratified `100 km` spatial block CV (`spatial_block_cv_splits`), plus `50 km` buffered CV and Leave-One-District-Out (LODO). Stratified fold assignment spreads adjacent positive blocks across folds, and the 3 repeats vary little because the largest positive blocks (8 and 3 positive cells) are fixed in folds 0 and 3. GA comparators (`ga_comprehensive`, `ga_consistent`, tagged `GA-2020`) are verified against `Metadata Statement180920.docx` in GA eCat `130587` (Murr et al., copyright 2019, last revision `18/09/2020`). Hard rules enforced by tests in `packages/core/tests/`: `assert_no_ga_baseline_columns`, `assert_layer_sources`, `assert_no_extreme_values`, and `test_spatial_block_cv_disjoint_blocks_and_stratified_positives`.

![Desktop Map](docs/screenshots/desktop_map.png)

---

## 4. Validation Results

All headline metrics use pooled within-fold percentile ranks with `2,000`-resample **block-level** 95% CIs (more honest than deposit-level CIs due to spatial clustering). Every column evaluates the exact same deposit subset (`n=25` pooled; `n=20` across `6` blocks under `50 km` buffering; `n=10` TC→MI and `n=15` MI→TC for LODO):

| Model | Pooled (`n=25`) AUC [Block CI] | Pooled Cap@10% | 50 km Buffered (`n=20`) AUC | LODO TC→MI (`n=10`) AUC | LODO MI→TC (`n=15`) AUC |
|---|---:|---:|---:|---:|---:|
| `no_high_risk` (LR, 14 fam) | 0.933 [0.884, 0.959] | 68.0% | 0.636 [0.405, 0.821] | 0.350 [0.241, 0.460] | 0.162 [0.074, 0.191] |
| `baseline` (geom. mean) | 0.898 [0.792, 0.965] | 80.0% | 0.920 [0.780, 0.973] | 0.800 [0.755, 0.868] | 0.975 [0.916, 0.992] |
| `all_families` (LR, 18 fam) | 0.894 [0.729, 0.969] | 76.0% | 0.666 [0.262, 0.906] | 0.235 [0.095, 0.450] | 0.547 [0.164, 0.663] |
| `ga_comprehensive` (`IOCG_Final`) | 0.875 [0.766, 0.948] | 60.0% | 0.901 [0.765, 0.953] | 0.773 [0.697, 0.850] | 0.953 [0.886, 0.972] |
| `ga_consistent` (`IOCG_C`) | 0.779 [0.659, 0.905] | 36.0% | 0.752 [0.612, 0.895] | 0.932 [0.894, 0.974] | 0.827 [0.627, 0.877] |
| `low_risk_only` (LR, 5 fam) | 0.749 [0.706, 0.813] | 4.0% | 0.517 [0.378, 0.785] | 0.304 [0.273, 0.368] | 0.395 [0.375, 0.464] |

Baseline ablations (`n=25` pooled): `baseline_all_18` (`0.898`, Cap@10% `80.0%`), `baseline_no_high_risk` (`0.882`, `72.0%`), `baseline_drop_source` (`0.868`, `76.0%`), `baseline_drop_energy` (`0.922`, `76.0%`), `baseline_drop_pathway` (`0.877`, `60.0%`), `baseline_drop_deposition` (`0.879`, `60.0%`).

![Pooled Success-Rate Curves](docs/figures/success_rate_curves.png)

---

## 5. Honest Findings

1. **No winner is declared**: The top two models' 95% block-bootstrap AUC CIs overlap (and the top three models all overlap pairwise) across `n=25` positives in `8` blocks across `2` districts.
2. **LR does not transfer**: `no_high_risk` (chosen as the headline regression variant after Fold 4 overfitting on `all_families`) drops from `0.933` to `0.636` under `50 km` buffering (where folds train on `4–18` positives) and collapses in LODO (`0.162–0.350`), with standardized coefficients up to `~12` and `7/14` sign flips between districts (`C = 1.0`, effectively unregularised under balanced class weights; in-sample LR failure table in `docs/validation.md` Section 6 is explicitly labelled in-sample).
3. **Baseline stability & caveat**: Fixed-weight `baseline` is stable across `50 km` buffering (`0.920`) and per-district checks (`0.800–0.975`), **but** its inputs are GA criterion layers that may embed prior geological knowledge.

---

## 6. Top 10 Exploration Targets (`min_km_from_known=10`, `min_spacing_km=20`)

All 10 non-overlapping top targets fall in **Tennant Creek** (driven primarily by `D2` mafic heat engines, `D1` felsic heat engines, `P1`/`P2` pathway structures, `T1c` hematite-rich bodies, and `D3` deep mafic underplate; `S6` is not a top-3 driver for any of the 10 targets and is `0` at the Tennant Creek probe cell `c_302_74`):

| Rank | Cell | District | Lat | Lon | Score | Pct | Nearest Known Deposit | Primary Driver |
|---:|---|---|---:|---:|---:|---:|---|---|
| 1 | `c_317_108` | Tennant Creek | -19.9064 | 134.8492 | 75.3 | 100.0 | Golden Forty (60.7 km) | Mafic-ultramafic igneous rocks (energy) (+0.255) |
| 2 | `c_284_62` | Tennant Creek | -19.3281 | 133.9571 | 71.8 | 100.0 | Orlando (14.36 km) | Mafic-ultramafic igneous rocks (energy) (+0.265) |
| 3 | `c_313_60` | Tennant Creek | -19.8506 | 133.9272 | 68.8 | 100.0 | Chariot/Malbec West (28.13 km) | Mafic-ultramafic igneous rocks (energy) (+0.255) |
| 4 | `c_319_81` | Tennant Creek | -19.9522 | 134.3320 | 66.5 | 100.0 | Juno (29.26 km) | Mafic-ultramafic igneous rocks (energy) (+0.253) |
| 5 | `c_289_89` | Tennant Creek | -19.4097 | 134.4743 | 59.2 | 100.0 | Mauretania (24.95 km) | Crustal domain boundary zone (pathway) (+0.285) |
| 6 | `c_341_118` | Tennant Creek | -20.3336 | 135.0520 | 57.7 | 99.9 | Golden Forty (105.32 km) | Mapped fault within 2.5 km (pathway) (+0.319) |
| 7 | `c_334_101` | Tennant Creek | -20.2147 | 134.7219 | 55.3 | 99.9 | Golden Forty (72.68 km) | Mapped fault within 2.5 km (pathway) (+0.273) |
| 8 | `c_281_74` | Tennant Creek | -19.2706 | 134.1852 | 54.9 | 99.9 | Goanna (21.01 km) | Dense low-magnetic (hematite-rich) rocks (deposition) (+0.279) |
| 9 | `c_283_49` | Tennant Creek | -19.3134 | 133.7086 | 53.6 | 99.9 | Warrego (18.92 km) | Mafic-ultramafic igneous rocks (energy) (+0.263) |
| 10 | `c_322_125` | Tennant Creek | -19.9891 | 135.1776 | 52.8 | 99.9 | Golden Forty (95.86 km) | Dense low-magnetic (hematite-rich) rocks (deposition) (+0.306) |

### Target sensitivity to high-risk families

- **Top 5% cell overlap (`baseline_all_18` vs `baseline_no_high_risk`)**: **8,015 / 9,628 cells (83.2%)** (Jaccard 71.3%).
- **High-risk families (`T1a`, `T3`, `S4`, `S5`) in top-3 drivers of the 10 targets**: **0 / 10**.
- **Percentiles under `baseline_no_high_risk`**: `#1 c_317_108`: 100.00 (vs 100.00); `#2 c_284_62`: 100.00 (vs 100.00); `#3 c_313_60`: 99.93 (vs 100.00); `#4 c_319_81`: 99.65 (vs 99.99); `#5 c_289_89`: 99.47 (vs 99.96); `#6 c_341_118`: 99.89 (vs 99.95); `#7 c_334_101`: 95.12 (vs 99.93); `#8 c_281_74`: 99.88 (vs 99.92); `#9 c_283_49`: 99.66 (vs 99.90); `#10 c_322_125`: 99.99 (vs 99.89). Nine of 10 remain above percentile 99.4; `#7 c_334_101` drops 4.81 points to 95.12.

---

## 7. Failure Analysis of Low-Scoring Deposits

Only **1** of the 28 positive deposits scores below the 50th percentile under `baseline`: **Kalman** (`Ernest Henry-type copper-gold`, Cloncurry–Mount Isa), scoring **`10.05` (percentile `29.4`)**. Likely causes: Kalman is a structurally controlled Cu-Mo-Au-Re deposit on the Pilgrim Fault with weaker regional magnetite/hematite (`T1b`/`T1c`) and mafic underplate (`D3`) signatures at `2 km` resolution, and relies on local mapped fault/geology layers where regional geophysical evidence is silent or muted.

![Explain Panel](docs/screenshots/explain_panel.png)

---

## 8. Analyst Evaluation Results

The grounded AI analyst (`/ask`) executes tool calls through FastAPI's `ASGITransport` and verifies every number against tool outputs (`grounding.py`) with 1 repair round and deterministic fallback.
- **Live LLM Evaluation (`make eval`)**: **live eval not run** (no `LLM_API_KEY` or `LLM_BASE_URL` configured in `.env`). No live pass, groundedness, or fallback numbers are claimed.
- **Mock Evaluation (`make eval-mock`, `eval/results/mock/`, scripted LLM — not evidence of live behaviour)**: `10/10` (`3/3` each) on `eval/questions.yaml`, `12/12` on `eval/extra_dev.yaml`, and `8/8` on `eval/extra_heldout.yaml`.

---

## 9. Limitations & What I'd Do With Another Week

- **Limitations**: Positive-unlabelled labels (`n=25` cells in `8` blocks); `0` = "no evidence" conflates true absence with missing survey coverage (tracked via `confidence` = data coverage); `logreg` overfits within districts; `eval/run_eval.py` keyword checks are brittle by design.
- **With another week**: (1) Run 3-repeat live LLM evaluation and held-out evaluation against a configured provider; (2) add district-stratified / balanced target quota options to `/targets` so Cloncurry–Mount Isa targets surface alongside Tennant Creek; (3) test PU-learning bagging / spatial-regularized GAMs against `baseline`; (4) cache per-family intermediate rasters to cut cold `features` runtime further.
