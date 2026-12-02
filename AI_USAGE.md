# AI Usage Log

This file records how AI assistance was used across every phase of GeoMine, what I reviewed and corrected, an honest hours log, and decisions made against or refining agent output.

## Tools Used
- **Antigravity coding agent**: Repository scaffolding, pipeline CLI (`packages/core`), FastAPI backend (`apps/api`), React + Leaflet SPA (`apps/web`), Playwright E2E suite, and test/eval harnesses.
- **Claude**: Architecture planning, spatial CV / leakage-guard design, and system prompt / groundedness rule drafting.
- **OpenAI-compatible LLM provider** (`LLM_BASE_URL` / `LLM_MODEL`): Runtime backend for the `/ask` mineral analyst (optional; app runs fully without it).

## What I Reviewed & Corrected
- **Deposit label widening**: Kept `Principal deposit type` strictly to `{Tennant Creek-type copper-gold, Ernest Henry-type copper-gold}` (`28` rows / `25` cells) rather than widening to secondary types (`29` rows).
- **CV tie handling & buffered bug**: Required explicit tie-aware capture@k, block-level bootstrap CIs, and evaluating all models on the exact same `n=20` buffered subset after catching a fold with 0 training positives.
- **Baseline weight freeze & LR framing**: Verified `baseline_weights.yaml` (`0.25` each, `eps=0.05`) was committed before any evaluation, and replaced "weights invert across districts" with exact standardized coefficient diagnostics (`7/14` sign flips, overfitting/collinearity) and explicit "uncalibrated model index, NOT a probability" wording.
- **Web Mercator (`EPSG:3857`) & driver text**: Caught `EPSG:4326` ~4 km overlay stretch, switched PNGs to `EPSG:3857`, rewrote `T2` and driver templates to match `layers.yaml` literally, and fixed `"(below typical, +0.000)"` -> `"(typical, +0.000)"`.
- **Linux `OpenFileGDB` raster support & UI redesign**: Required cold Linux container testing (uncovering missing `OpenFileGDB` raster support in PyPI's `rasterio` wheel and switching `pipeline` to `ghcr.io/osgeo/gdal:ubuntu-small-3.9.2`), rejected real Chrome remote debugging in favor of bundled Playwright Chromium, and directed the obsidian studio UI redesign.

## Hours Log by Phase (Rough Estimate)
| Phase | Scope | Hours |
|---|---|---:|
| 0–1 | Scaffold, GA download, GDB/Excel inventory | ~2.5 |
| 2–3 | `EPSG:3577` grid, labels, 18 feature families, baseline | ~4.0 |
| 4–6 | Spatial block CV, buffered/LODO diagnostics, tie fixes, `validation.md` | ~5.0 |
| 7 | FastAPI service, `EPSG:3857` overlays, OpenAPI, Docker | ~4.5 |
| 8 | React + Leaflet SPA, studio theme redesign, Playwright E2E | ~4.5 |
| 9 | Grounded AI analyst, `grounding.py`, `eval/` harness, Linux cold-run | ~4.0 |
| 10 | `REPORT.md`, `make_report_numbers.py`, clean-clone verification, video script | ~2.5 |
| **Total** | | **~27.0** |

## Decisions Made Against Agent Output
1. **Rejected widening deposit labels** to secondary types (`Mount Colin`) to keep label purity.
2. **Rejected declaring a winning model**; enforced overlapping-CI honesty across `README.md`, `validation.md`, and the UI.
3. **Rejected Chrome DevTools remote debugging on user profile**; replaced with isolated Playwright Chromium + CI E2E.
4. **Rejected `EPSG:4326` overlay rendering** and **uncalibrated `logreg` probability wording** in favor of `EPSG:3857` and explicit uncalibrated-index caveats.
5. **Rejected claiming live LLM eval numbers** without `.env` credentials; reported `make eval-mock` honestly and flagged live eval as pending key configuration.
