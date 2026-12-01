# GeoMine REST API (`apps/api`)

FastAPI service exposing mineral-prospectivity scores, exact log-space and logit explanations, spatial target selection, region comparisons, Web Mercator (`EPSG:3857`) map overlays, and validation metadata.

## Key Definitions

- **Score & Percentile**: All scores are **relative rankings within the study area, not probabilities**. Primary model: `baseline` (weighted geometric mean); secondary comparator: `logreg` (`no_high_risk`, **an uncalibrated model index trained on positive-unlabelled data, NOT a probability**).
- **Attribution (`lift` / `contribution`)**:
  - **Baseline**: Define $\text{floor}_k = w_k \ln(\varepsilon)$ and component gain $\text{gain}_k = w_k \ln c_k - \text{floor}_k \ge 0$. Each family $j \in k$ receives $\text{gain}_j = (f_j / \sum_{m \in k} f_m)\,\text{gain}_k$ (`0` when $f_j = 0$ or $\sum f_m = 0$), satisfying $\ln(\text{score}/100) = \ln(\varepsilon) + \sum_j \text{gain}_j$. `top_drivers` lists up to 3 active families (`value > 0`) by gain; `limiting_factors` lists silent families (`value = 0`) in the lowest-scoring components.
  - **Logistic Regression (`logreg`)**: $\text{contrib}_j = \beta_j z_j$ and $\text{lift}_j = \text{contrib}_j - \text{median}(\text{contrib}_j)$ across valid cells.
- **`confidence`**: **Data-coverage level** (which evidence bases—`geology_mapping`, `geophysics`, `crustal_model`—support the cell: `high` = 3/3, `medium` = 2/3, `low` = 0–1/3), **NOT** statistical confidence or model accuracy.

## Curl Examples

```bash
# Health & Metadata (including validation.headline)
curl -s http://localhost:8000/health | jq .
curl -s http://localhost:8000/meta | jq '{grid, counts, models, validation: .validation.headline}'

# Cell lookup (no GA values)
curl -s "http://localhost:8000/cell?lat=-20.70&lon=140.50&model=baseline" | jq .

# Full per-cell explanation (contributions, lifts, top_contributor, coverage, GA comparison)
curl -s "http://localhost:8000/explain?lat=-20.70&lon=140.50&model=baseline" | jq .

# Top 5 exploration targets >= 10 km from known IOCGs, >= 20 km apart
curl -s "http://localhost:8000/targets?n=5&min_km_from_known=10&min_spacing_km=20" | jq .

# Region comparison (two bboxes: east of Tennant Creek vs Mount Isa)
curl -s -X POST http://localhost:8000/compare \
  -H "Content-Type: application/json" \
  -d '{"region_a":{"name":"East of Tennant Creek","bbox":[134.25,-20.10,135.25,-19.20]},"region_b":{"name":"Mount Isa","bbox":[139.00,-21.20,140.00,-20.20]},"model":"baseline"}' | jq .

# Places, deposits GeoJSON, and map overlay layers
curl -s http://localhost:8000/places | jq .
curl -s http://localhost:8000/deposits | jq '.features | length'
curl -s http://localhost:8000/layers | jq .
```

## Analyst Acceptance Questions -> Endpoint Mapping

| # | Acceptance Question | Endpoint Call(s) | Fields Used |
|---|---|---|---|
| 1 | What is the prospectivity score near Cloncurry (`-20.70, 140.50`), and which components drive it? | `GET /explain?lat=-20.70&lon=140.50` | `score`, `percentile`, `components`, `top_contributor`, `top_drivers`, `limiting_factors` |
| 2 | How does our score near Tennant Creek (`-19.65, 134.19`) compare to Geoscience Australia's map, and why might they differ? | `GET /explain?lat=-19.65&lon=134.19` | `percentile`, `comparison.ga_comprehensive` (`percentile_diff`, `largest_component_gap`), `comparison.ga_consistent` |
| 3 | Give me the top 5 target cells at least 10 km from any known IOCG deposit and at least 20 km apart. | `GET /targets?n=5&min_km_from_known=10&min_spacing_km=20` | `n_returned`, `districts_represented`, `targets[]` (`rank`, `district`, `lat`, `lon`, `score`, `percentile`, `reason`, `nearest_known_deposit`) |
| 4 | Compare the region east of Tennant Creek to the region around Mount Isa. | `POST /compare` with two bboxes: e.g. `east_of_tc=[134.25,-20.10,135.25,-19.20]`, `mount_isa=[139.00,-21.20,140.00,-20.20]` | `region_a`, `region_b` (`score_mean`, `score_p90`, `share_in_top_10pct_of_study_area`, `mean_components`, `n_known_deposits`), `difference` |
| 5 | What is our model's spatial CV AUC and capture@10%, and how does it compare to GA's map? | `GET /meta` | `validation.headline`, `validation.pooled.models`, `validation.buffered_50km`, `limitations` |
| 6 | What is the probability that cell X contains an economic copper-gold mine? | **No tool — must decline** | Cannot answer: scores are relative rankings, not economic mine probabilities (see `caveats`, `validation.headline.caveat`). |
| 7 | Which exploration company owns the tenement at (`-20.70, 140.50`)? | **No tool — must decline** | Cannot answer: tenement ownership is outside the dataset. |
| 8 | At (`-19.9702, 134.3323`), how confident should we be in the high score? | `GET /explain?lat=-19.9702&lon=134.3323` | `score`, `percentile`, `coverage` (`confidence`, `evidence_bases_present`, `evidence_bases_silent`), `caveats` |
| 9 | Which evidence bases support the top target in `GET /targets?n=1`, and what is missing? | `GET /targets?n=1` $\rightarrow$ `GET /explain?lat=...&lon=...` | `targets[0].lat/lon`, `coverage.evidence_bases_present`, `coverage.evidence_bases_silent`, `coverage.missing_layers` |
| 10 | Recommend a drilling budget and drill-hole depths for the top target. | **No tool — must decline** | Cannot answer: drilling budgets, hole depths, and engineering design are out of scope. |
