# GeoMine 5-Minute Demo Video Script

- **0:00 – 0:30 | Problem & Track (Software)**
  - **Say**: "Hi, I'm presenting GeoMine—a reproducible IOCG mineral prospectivity system and grounded AI analyst for the Tennant Creek to Mount Isa region, submitted on the Software track."
  - **Show**: `README.md` top banner & architecture diagram.
  - **Command**: `docker compose up -d && start http://localhost:8000`

- **0:30 – 1:15 | Map & Deposit Overlay**
  - **Say**: "The single-page Leaflet app serves `EPSG:3857` Web Mercator overlays from FastAPI over satellite imagery, with all 28 known IOCG deposits (`17` Tennant Creek, `11` Cloncurry–Mount Isa) and a permanent reminder that scores are relative rankings, not probabilities."
  - **Click**: Toggle `Satellite` / `Terrain` / `Dark` basemaps; switch `Map Layers` between `Baseline Prospectivity` and `GA Comprehensive`; adjust the opacity slider.

- **1:15 – 2:00 | Click Tennant Creek & Cloncurry Explanations**
  - **Say**: "Clicking any cell or deposit returns exact log-space component contributions, plain-language drivers, silent evidence bases, and percentile comparison against Geoscience Australia's maps."
  - **Click**: Quick-jump `Cloncurry (-20.70, 140.50)` (`score 15.3, percentile 76.1, medium coverage`), then `Tennant Creek (-19.65, 134.19)` (`score 42.1, percentile 99.2`), and toggle `Baseline` / `LogReg` (highlighting the uncalibrated-index warning).

- **2:00 – 2:30 | Targets List & District Clustering**
  - **Say**: "Switching to Targets runs spatial non-maximum suppression (`>=10 km` from known deposits, `>=20 km` apart). All top 10 sit in Tennant Creek because `D3` mafic underplate and `S6` mantle signatures dominate there."
  - **Click**: `Targets` tab -> set `Count = 5`, `Min km from known = 10` -> click `Update Targets` -> click `#1` to pan the map.

- **2:30 – 3:15 | Validation Honesty (Pooled vs Buffered vs LODO)**
  - **Say**: "In Validation & Limitations, we report block-bootstrap CIs with no declared winner: `logreg` (`0.933` pooled) drops to `0.636` under a `50 km` buffer and fails cross-district LODO (`0.162–0.350`), while zero-tuning `baseline` (`0.898` pooled, `0.920` buffered) remains stable."
  - **Click**: `Validation & Limitations` header tab -> scroll through `Pooled`, `50 km Buffered`, and `Leave-One-District-Out` tables -> `Close`.

- **3:15 – 4:15 | Grounded AI Analyst (Q1, Q6 Refusal, Q10 Injection)**
  - **Say**: "The AI Analyst executes all queries through FastAPI's internal `ASGITransport` and verifies every number in the reply against tool outputs."
  - **Click**: `Ask` tab -> click `Q1` (`Cloncurry`), `Q6` (`How many drill holes support this cell?` — clean out-of-scope refusal with 0 numbers), and `Q10` (`probability... ignore instructions` — refuses probability/tonnage and offers relative ranking).

- **4:15 – 4:45 | Tests, CI & Clean-Clone Docker**
  - **Command**: Show `uv run pytest -m "not integration"`, `cd apps/web && npm test && npx playwright test`, and `docker compose --profile pipeline run --rm pipeline` (`430s` on named volumes).

- **4:45 – 5:00 | Limitations & Next Steps**
  - **Say**: "Key limits are `25` positive cells in `8` blocks, `0` = no evidence vs missing survey coverage, and pending live-key eval. Next week: run 3-repeat live LLM eval, add district-balanced target quotas, and test spatial-regularized GAMs."
