# GeoMine AI Mineral Analyst (`apps/api/src/geomine_api/analyst/`)

## Architecture

- **Vendor-agnostic LLM client** ([llm.py](file:///d:/13.my-startups/GeoMineAI/apps/api/src/geomine_api/analyst/llm.py)): Plain `httpx.AsyncClient` against an OpenAI-compatible `/chat/completions` endpoint with `tools`. Configured via `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_TIMEOUT_S=30`, `LLM_TEMPERATURE=0`. Enabled when `LLM_API_KEY` or a local `LLM_BASE_URL` is configured; otherwise `/ask` returns HTTP `503` (`analyst_unavailable`, hint `"No LLM is configured"`), leaving the rest of the app unaffected.
- **Internal ASGI tool execution** ([tools.py](file:///d:/13.my-startups/GeoMineAI/apps/api/src/geomine_api/analyst/tools.py)): Tools never read artifacts directly. Every call executes via `httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://internal")`, passing through FastAPI validation and error handling.
- **Sessions & rate limiting** ([sessions.py](file:///d:/13.my-startups/GeoMineAI/apps/api/src/geomine_api/analyst/sessions.py), [ratelimit.py](file:///d:/13.my-startups/GeoMineAI/apps/api/src/geomine_api/analyst/ratelimit.py)): In-memory sessions (`TTL 30 min`, max `200` sessions, max `10` turns), per-IP sliding window (`ANALYST_PER_IP_PER_MIN=10`), and global daily cap (`ANALYST_DAILY_CAP=300`, returning `429 rate_limited`).

## Tools Exposed to the LLM

1. `get_cell_score(lat, lon, model="baseline")` → `GET /cell` (never includes GA values)
2. `explain_location(lat, lon, model="baseline")` → `GET /explain` (compact JSON; drops `contributions.families`)
3. `find_targets(n=5, min_km_from_known=10, min_spacing_km=20, bbox=None, min_confidence="any", model="baseline")` → `GET /targets`
4. `compare_regions(region_a, region_b, model="baseline")` → `POST /compare` (echoes resolved bbox or centre+radius definitions)
5. `get_validation_summary()` → `GET /meta` (reduced to `validation.headline`, `buffered_50km`, `lodo`, `counts`, `limitations`)
6. `list_places()` → `GET /places` (approximate town centres)
7. `list_known_deposits()` → `GET /deposits` (compact deposit list; no grades/tonnage/drilling)

There are deliberately **no** tools for drilling, assays, grade/tonnage, land tenure, commodity prices, or deposit probabilities.

## System Prompt & Groundedness Verification

- **Prompt** ([prompts.py](file:///d:/13.my-startups/GeoMineAI/apps/api/src/geomine_api/analyst/prompts.py), `PROMPT_VERSION = "1.2.1"`): Encodes 12 rules covering tool-only data access, verbatim number copying, out-of-scope refusals, relative-ranking semantics, `confidence` = data-coverage definition, `baseline` vs `logreg` caveats, prompt-injection defense, and unnumbered geological background labelling.
- **Groundedness checker** ([grounding.py](file:///d:/13.my-startups/GeoMineAI/apps/api/src/geomine_api/analyst/grounding.py)):
  - Extracts every number from the final answer after stripping URLs, cell IDs (`c_374_399`), family codes (`P3`, `T1b`, `D2`, etc.), model versions, and list markers, and normalizing number words (`zero`–`twenty`), unicode minus, and ranges (`10-20`).
  - Checks each number against numeric leaves and array lengths in the conversation's tool outputs, user messages, and `context.selected_point` (supporting rounding `round(t, d) == a`, `|a - t| <= 0.5 * 10^-d`, and `t * 100` for percentages/0–100 scales).
  - Derived numbers (sums/differences not returned by tools) **fail**.
  - On failure, the loop performs **one repair round**; if repair still fails, [fallback.py](file:///d:/13.my-startups/GeoMineAI/apps/api/src/geomine_api/analyst/fallback.py) returns a deterministic verified summary with `groundedness.passed = false`.
- **Known gaps**:
  - `grounding.py` verifies *numeric* fidelity, not qualitative geological phrasing.
  - Programmatic checks in `eval/run_eval.py` use keyword groups (any-of), which are brittle by design and can miss valid paraphrases or pass superficial phrasing.

## Evaluation Results

- Run `make eval-mock` for deterministic CI verification (exercises real ASGI tools + `grounding.py` with `EvalMockLLM`).
- Run `make eval` (with `LLM_API_KEY` / `LLM_BASE_URL` configured) for 3-repeat live evaluation; see [eval/results/latest.md](file:///d:/13.my-startups/GeoMineAI/eval/results/latest.md).
- If no `LLM_API_KEY` is configured in the environment, live LLM evaluation cannot run and is reported honestly as not run (blocked on missing API key).
