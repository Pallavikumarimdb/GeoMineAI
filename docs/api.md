# GeoMine REST API (`apps/api`)

FastAPI service exposing mineral-prospectivity scores, exact log-space and logit explanations, spatial target selection, region comparisons, map overlays, and validation metadata.

All scores are **relative rankings within the study area, not probabilities**. Primary model: `baseline` (weighted geometric mean); secondary comparator: `logreg` (`no_high_risk`).

## Curl Examples

```bash
# Health & Metadata
curl -s http://localhost:8000/health | jq .
curl -s http://localhost:8000/meta | jq '{grid, counts, models}'

# Cell lookup (no GA values)
curl -s "http://localhost:8000/cell?lat=-20.70&lon=140.50&model=baseline" | jq .

# Full per-cell explanation (contributions, lifts, coverage, GA comparison)
curl -s "http://localhost:8000/explain?lat=-20.70&lon=140.50&model=baseline" | jq .

# Top 5 exploration targets >= 10 km from known IOCGs, >= 20 km apart
curl -s "http://localhost:8000/targets?n=5&min_km_from_known=10&min_spacing_km=20" | jq .

# Region comparison (50 km radius around Tennant Creek vs Mount Isa)
curl -s -X POST http://localhost:8000/compare \
  -H "Content-Type: application/json" \
  -d '{"region_a":{"name":"Tennant Creek","lat":-19.65,"lon":134.19,"radius_km":50},"region_b":{"name":"Mount Isa","lat":-20.7256,"lon":139.4927,"radius_km":50},"model":"baseline"}' | jq .

# Places, deposits GeoJSON, and map overlay layers
curl -s http://localhost:8000/places | jq .
curl -s http://localhost:8000/deposits | jq '.features | length'
curl -s http://localhost:8000/layers | jq .
```

## Analyst Acceptance Questions -> Endpoint Mapping

| # | Analyst Question | Endpoint Call(s) | Fields Used | Status |
|---|---|---|---|---|
| 1 | What is the prospectivity score and rank at Cloncurry (`-20.70, 140.50`)? | `GET /cell?lat=-20.70&lon=140.50` | `score`, `percentile`, `components`, `confidence` | Supported |
| 2 | Why did this cell score high or low? | `GET /explain?lat=-20.70&lon=140.50` | `contributions`, `top_drivers`, `limiting_factors` | Supported |
| 3 | Which evidence bases support this cell, and is data missing? | `GET /explain?lat=-20.70&lon=140.50` | `coverage.evidence_bases_present`, `evidence_bases_silent`, `missing_layers`, `confidence` | Supported |
| 4 | How does our score compare with Geoscience Australia's maps at this location? | `GET /explain?lat=-20.70&lon=140.50` | `comparison.ga_comprehensive`, `comparison.ga_consistent` (`percentile_diff`, `largest_component_gap`) | Supported |
| 5 | What are the top 5 greenfield targets at least 10 km from known IOCG deposits? | `GET /targets?n=5&min_km_from_known=10&min_spacing_km=20` | `targets[]` (`rank`, `lat`, `lon`, `score`, `percentile`, `reason`, `nearest_known_deposit`) | Supported |
| 6 | How does the Tennant Creek district compare to Mount Isa? | `POST /compare` (50 km radius circles) | `region_a`, `region_b` (`score_mean`, `score_p90`, `share_in_top_10pct_of_study_area`, `mean_components`, `n_known_deposits`), `difference` | Supported |
| 7 | How well validated are the models, and what are the caveats? | `GET /meta` | `validation.pooled`, `validation.buffered_50km`, `validation.lodo`, `limitations` | Supported |
| 8 | Where are the known IOCG deposits and how does the baseline rank them? | `GET /deposits` | `features[].properties` (`name`, `type`, `district`, `baseline_score`, `baseline_percentile`) | Supported |
| 9 | What map overlays are available for the web map? | `GET /layers`, `GET /layers/{name}.png`, `GET /layers/footprint.geojson` | `layers[].bounds`, `layers[].legend` | Supported |
| 10 | Answer a natural-language exploration question with grounded citations (`/ask`) | `POST /ask` | `answer`, `tool_calls`, `groundedness` | **Not yet (Phase 9; returns 503 `analyst_unavailable`)** |
