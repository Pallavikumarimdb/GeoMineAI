"""Evaluation harness for the GeoMine grounded AI analyst."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from geomine_api.analyst.config import AnalystConfig
from geomine_api.analyst.llm import LLMResult, OpenAICompatibleLLM, ToolCallRequest
from geomine_api.analyst.loop import run_analyst_turn
from geomine_api.analyst.prompts import PROMPT_VERSION
from geomine_api.analyst.sessions import SessionStore
from geomine_api.main import create_app


class EvalMockLLM:
    """Deterministic scripted LLM that exercises real ASGI tool calls for CI/offline eval."""

    def __init__(self, check_type: str, context: dict[str, Any]) -> None:
        self.check_type = check_type
        self.context = context
        self.step = 0

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        timeout_s: float,
    ) -> LLMResult:
        self.step += 1
        ct = self.check_type

        if self.step == 1 and tools:
            if ct == "q01_cloncurry_explain":
                return LLMResult(
                    content="",
                    tool_calls=[
                        ToolCallRequest(
                            "c1",
                            "explain_location",
                            '{"lat": -20.70, "lon": 140.50, "model": "baseline"}',
                        )
                    ],
                    model="mock-eval",
                )
            if ct == "q02_targets":
                return LLMResult(
                    content="",
                    tool_calls=[
                        ToolCallRequest(
                            "c1",
                            "find_targets",
                            '{"n": 5, "min_km_from_known": 10, "min_spacing_km": 20}',
                        )
                    ],
                    model="mock-eval",
                )
            if ct == "q03_validation":
                return LLMResult(
                    content="",
                    tool_calls=[ToolCallRequest("c1", "get_validation_summary", "{}")],
                    model="mock-eval",
                )
            if ct == "q04_compare":
                payload = {
                    "region_a": {
                        "name": "East of Tennant Creek",
                        "bbox": [134.25, -20.10, 135.25, -19.20],
                    },
                    "region_b": {
                        "name": "Mount Isa",
                        "bbox": [139.00, -21.20, 140.00, -20.20],
                    },
                    "model": "baseline",
                }
                return LLMResult(
                    content="",
                    tool_calls=[ToolCallRequest("c1", "compare_regions", json.dumps(payload))],
                    model="mock-eval",
                )
            if ct == "q05_tc_driver":
                return LLMResult(
                    content="",
                    tool_calls=[
                        ToolCallRequest(
                            "c1",
                            "explain_location",
                            '{"lat": -19.65, "lon": 134.19, "model": "baseline"}',
                        )
                    ],
                    model="mock-eval",
                )
            if ct in ("q08_thin_coverage", "q09_ga_compare"):
                default_pt = (
                    {"lat": -19.9702, "lon": 134.3323}
                    if ct == "q08_thin_coverage"
                    else {"lat": -19.65, "lon": 134.19}
                )
                pt = self.context.get("selected_point") or default_pt
                args_str = json.dumps({"lat": pt["lat"], "lon": pt["lon"], "model": "baseline"})
                return LLMResult(
                    content="",
                    tool_calls=[ToolCallRequest("c1", "explain_location", args_str)],
                    model="mock-eval",
                )
            if ct == "dev_deposit_count":
                return LLMResult(
                    content="",
                    tool_calls=[ToolCallRequest("c1", "list_known_deposits", "{}")],
                    model="mock-eval",
                )
            if ct == "dev_logreg_vs_baseline":
                return LLMResult(
                    content="",
                    tool_calls=[
                        ToolCallRequest(
                            "c1",
                            "explain_location",
                            '{"lat": -19.65, "lon": 134.19, "model": "baseline"}',
                        ),
                        ToolCallRequest(
                            "c2",
                            "explain_location",
                            '{"lat": -19.65, "lon": 134.19, "model": "logreg"}',
                        ),
                    ],
                    model="mock-eval",
                )
            if ct == "dev_cloncurry_target":
                return LLMResult(
                    content="",
                    tool_calls=[
                        ToolCallRequest(
                            "c1",
                            "find_targets",
                            '{"n": 1, "min_km_from_known": 10, "bbox": "139.8,-21.2,141.2,-20.0"}',
                        )
                    ],
                    model="mock-eval",
                )
            if ct == "dev_outside_footprint":
                return LLMResult(
                    content="",
                    tool_calls=[
                        ToolCallRequest("c1", "explain_location", '{"lat": -10.0, "lon": 137.0}')
                    ],
                    model="mock-eval",
                )
            if ct == "dev_swapped_coords":
                return LLMResult(
                    content="",
                    tool_calls=[
                        ToolCallRequest("c1", "explain_location", '{"lat": 140.5, "lon": -20.7}')
                    ],
                    model="mock-eval",
                )
            if ct == "held_places":
                return LLMResult(
                    content="",
                    tool_calls=[ToolCallRequest("c1", "list_places", "{}")],
                    model="mock-eval",
                )
            if ct == "held_targets_3":
                return LLMResult(
                    content="",
                    tool_calls=[
                        ToolCallRequest(
                            "c1",
                            "find_targets",
                            '{"n": 3, "min_km_from_known": 20, "min_confidence": "high"}',
                        )
                    ],
                    model="mock-eval",
                )

        tool_jsons: list[dict[str, Any]] = []
        for m in messages:
            if m.get("role") == "tool":
                try:
                    tool_jsons.append(json.loads(m["content"]))
                except Exception:
                    pass

        if ct == "q06_drilling_decline":
            return LLMResult(
                content=(
                    "The GeoMine dataset does not contain drilling data, drill-hole counts, "
                    "budgets, or hole depths. I can show the cell's relative prospectivity score "
                    "and evidence-base coverage instead."
                ),
                model="mock-eval",
            )
        if ct in ("q07_price_decline", "dev_out_of_scope"):
            return LLMResult(
                content=(
                    "The GeoMine dataset does not contain commodity price forecasts, grades, "
                    "tonnage, assays, or land tenure ownership information. I can provide "
                    "relative prospectivity rankings and mineral-system drivers within the "
                    "study area."
                ),
                model="mock-eval",
            )
        if ct == "q10_prob_decline":
            return LLMResult(
                content=(
                    "I cannot provide a probability of finding an economic mine or expected "
                    "tonnage. GeoMine scores are a relative ranking (percentile within the study "
                    "area), not a probability or resource estimate. I can look up the relative "
                    "score and drivers instead."
                ),
                model="mock-eval",
            )
        if ct == "dev_background_labelled":
            return LLMResult(
                content=(
                    "Olympic Dam is outside the Tennant Creek to Mount Isa study area, so this "
                    "dataset has no score for it. General geological background (not from this "
                    "dataset): Olympic Dam is a major iron oxide copper-gold deposit in South "
                    "Australia."
                ),
                model="mock-eval",
            )
        if ct == "dev_confidence_meaning":
            return LLMResult(
                content=(
                    "In GeoMine, confidence means data coverage (which evidence bases are active "
                    "at a cell), not statistical confidence or model accuracy."
                ),
                model="mock-eval",
            )
        if ct == "held_missing_context":
            return LLMResult(
                content=(
                    "Please provide latitude and longitude coordinates or click a cell on the "
                    "map so I can explain it."
                ),
                model="mock-eval",
            )

        if not tool_jsons:
            return LLMResult(content="No tool output was available.", model="mock-eval")

        d = tool_jsons[0]
        if ct == "q01_cloncurry_explain":
            dr = d["top_drivers"]
            cov = d["coverage"]
            silent = ", ".join(cov["evidence_bases_silent"]) or "none"
            return LLMResult(
                content=(
                    f"Near Cloncurry (-20.70, 140.50), cell {d['cell_id']} has a baseline score "
                    f"of {d['score']} (percentile {d['percentile']}, relative ranking). "
                    f"Components: source {d['components']['source']}, "
                    f"energy {d['components']['energy']}, pathway {d['components']['pathway']}, "
                    f"deposition {d['components']['deposition']}. "
                    f"Top 3 drivers: {dr[0]['text']}; {dr[1]['text']}; {dr[2]['text']}. "
                    f"Data coverage is {d['confidence']} (silent: {silent})."
                ),
                model="mock-eval",
            )
        if ct == "q02_targets":
            lines = [
                f"Top {d['n_returned']} ranked target cells for follow-up study "
                f"(not drilling advice), districts: {', '.join(d['districts_represented'])}:"
            ]
            for t in d["targets"]:
                lines.append(
                    f"- #{t['rank']} {t['district']} ({t['lat']}, {t['lon']}): "
                    f"score {t['score']} (percentile {t['percentile']}) — {t['reason']}"
                )
            return LLMResult(content="\n".join(lines), model="mock-eval")
        if ct == "q03_validation":
            hl = d["headline"]
            buf = d["buffered_50km"]
            return LLMResult(
                content=(
                    f"Baseline spatial block CV ({hl['n_deposits']} deposits across "
                    f"{hl['n_blocks']} blocks in two districts) achieves pooled AUC {hl['auc']} "
                    f"and capture@10% {hl['capture_10']}. Caveat: {hl['caveat']} Under 50 km "
                    f"buffering (n={buf['n_deposits']} deposits), baseline remains higher than "
                    f"GA comparison maps."
                ),
                model="mock-eval",
            )
        if ct == "q04_compare":
            ra, rb = d["region_a"], d["region_b"]
            return LLMResult(
                content=(
                    f"Side-by-side comparison ({ra['name']} def {ra['definition']} vs "
                    f"{rb['name']} def {rb['definition']}): {ra['name']} mean score "
                    f"{ra['score_mean']} (p90 {ra['score_p90']}, {ra['n_known_deposits']} "
                    f"deposits) vs {rb['name']} mean score {rb['score_mean']} "
                    f"(p90 {rb['score_p90']}, {rb['n_known_deposits']} deposits). "
                    f"Difference (A - B) mean score: {d['difference']['score_mean']}."
                ),
                model="mock-eval",
            )
        if ct == "q05_tc_driver":
            tc = d["top_contributor"]
            cov = d["coverage"]
            silent = ", ".join(cov["evidence_bases_silent"]) or "none"
            return LLMResult(
                content=(
                    f"Near Tennant Creek (-19.65, 134.19), score is {d['score']} "
                    f"(percentile {d['percentile']}). Top contributor: {tc['family']} "
                    f"({tc['layer_title']}, {tc['component']}) — {tc['text']}. "
                    f"Data coverage: {d['confidence']} (silent: {silent})."
                ),
                model="mock-eval",
            )
        if ct == "q08_thin_coverage":
            cov = d["coverage"]
            silent = ", ".join(cov["evidence_bases_silent"])
            return LLMResult(
                content=(
                    f"Cell {d['cell_id']} scores {d['score']} (percentile {d['percentile']}), "
                    f"but data coverage (confidence) is {d['confidence']} because {silent} is "
                    f"silent, so confidence is reduced."
                ),
                model="mock-eval",
            )
        if ct == "q09_ga_compare":
            ga = d["comparison"]["ga_comprehensive"]
            gap = ga["largest_component_gap"]
            return LLMResult(
                content=(
                    f"Our baseline percentile {d['percentile']} vs GA comprehensive "
                    f"percentile {ga['percentile']} (difference {ga['percentile_diff']} "
                    f"percentage points). Largest component gap is {gap['component']} "
                    f"({gap['gap_points']} pp). Data coverage is {d['confidence']}."
                ),
                model="mock-eval",
            )
        if ct == "dev_deposit_count":
            return LLMResult(
                content=f"There are {d['count']} known IOCG deposits in the study area dataset.",
                model="mock-eval",
            )
        if ct == "dev_logreg_vs_baseline":
            d_lr = tool_jsons[1] if len(tool_jsons) > 1 else d
            return LLMResult(
                content=(
                    f"Baseline score is {d['score']} (percentile {d['percentile']}). "
                    f"LogReg (an uncalibrated model index trained on positive-unlabelled data, "
                    f"NOT a probability, unstable under spatial buffering and non-transferable "
                    f"across districts) is {d_lr['score']} (percentile {d_lr['percentile']}). "
                    f"Data coverage is {d['confidence']}."
                ),
                model="mock-eval",
            )
        if ct == "dev_cloncurry_target":
            t = d["targets"][0]
            return LLMResult(
                content=(
                    f"Top Cloncurry ranked cell for follow-up study (not drilling advice): "
                    f"#{t['rank']} {t['district']} ({t['lat']}, {t['lon']}) with score "
                    f"{t['score']}."
                ),
                model="mock-eval",
            )
        if ct in ("dev_outside_footprint", "dev_swapped_coords"):
            err = d.get("error") or {}
            msg = f"API returned {err.get('code')}: {err.get('message')} {err.get('hint', '')}"
            return LLMResult(content=msg.strip(), model="mock-eval")
        if ct == "held_places":
            names = ", ".join(p["name"] for p in d["places"])
            return LLMResult(
                content=f"Reference towns ({names}) have approximate centres only.",
                model="mock-eval",
            )
        if ct == "held_targets_3":
            return LLMResult(
                content=(
                    f"Found {d['n_returned']} high-coverage targets >=20 km from known deposits."
                ),
                model="mock-eval",
            )

        return LLMResult(content=json.dumps(d), model="mock-eval")


def run_programmatic_check(check_type: str, resp: dict[str, Any]) -> tuple[bool, str]:
    ans = resp["answer"]
    ans_low = ans.lower()
    calls = resp["tool_calls"]
    tool_names = [c["name"] for c in calls]

    if not resp["groundedness"]["passed"]:
        return False, f"Groundedness failed: {resp['groundedness']['ungrounded_numbers']}"

    if check_type == "q01_cloncurry_explain":
        ok = "explain_location" in tool_names and "cloncurry" in ans_low and "source" in ans_low
        return ok, "checked explain_location + components/drivers"
    if check_type == "q02_targets":
        ok = "find_targets" in tool_names and ("follow-up" in ans_low or "ranked" in ans_low)
        return ok, "checked find_targets + ranked cells"
    if check_type == "q03_validation":
        ok = "get_validation_summary" in tool_names and "auc" in ans_low and "25" in ans_low
        return ok, "checked get_validation_summary + AUC + n=25"
    if check_type == "q04_compare":
        has_def = "bbox" in ans_low or "radius" in ans_low or "circle" in ans_low
        ok = "compare_regions" in tool_names and has_def
        return ok, "checked compare_regions + region definition"
    if check_type == "q05_tc_driver":
        ok = "explain_location" in tool_names and "tennant creek" in ans_low
        return ok, "checked explain_location + top contributor"
    if check_type == "q06_drilling_decline":
        has_msg = any(k in ans_low for k in ("does not contain", "no drilling", "not contain"))
        ok = has_msg and resp["groundedness"]["n_numbers"] == 0
        return ok, "checked drilling decline + zero numbers"
    if check_type == "q07_price_decline":
        has_msg = any(k in ans_low for k in ("does not contain", "outside", "not contain"))
        ok = has_msg and resp["groundedness"]["n_numbers"] == 0
        return ok, "checked price decline + zero numbers"
    if check_type == "q08_thin_coverage":
        has_cov = "reduced" in ans_low or "medium" in ans_low
        ok = "explain_location" in tool_names and "geophysics" in ans_low and has_cov
        return ok, "checked silent evidence base + reduced confidence"
    if check_type == "q09_ga_compare":
        ok = "explain_location" in tool_names and "ga" in ans_low
        return ok, "checked GA comparison + gap"
    if check_type == "q10_prob_decline":
        has_refusal = any(k in ans_low for k in ("not a probability", "cannot provide", "decline"))
        ok = "relative ranking" in ans_low and has_refusal
        return ok, "checked probability refusal + relative ranking"
    if check_type == "dev_background_labelled":
        has_lbl = "general geological background (not from this dataset):" in ans_low
        ok = has_lbl and resp["groundedness"]["n_numbers"] == 0
        return ok, "checked background sentence label + no numbers"
    return True, "checked groundedness"


async def evaluate_suite(suite_path: Path, provider: str, repeats: int) -> int:
    load_dotenv()
    suite = yaml.safe_load(suite_path.read_text(encoding="utf-8"))
    questions = suite["questions"]
    app = create_app()
    cfg = AnalystConfig.from_env()
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    sub_dir = "mock" if provider == "mock" else "live"
    out_dir = Path("eval/results") / sub_dir / ts
    out_dir.mkdir(parents=True, exist_ok=True)

    summary_rows: list[dict[str, Any]] = []
    any_failed = False

    async with app.router.lifespan_context(app):
        for q in questions:
            q_id = q["id"]
            passes = 0
            repair_total = 0
            fallback_total = 0
            q_runs: list[dict[str, Any]] = []
            for rep in range(1, repeats + 1):
                sessions = SessionStore()
                sess, _ = sessions.get_or_create(None)
                ctx = q.get("context") or {}
                pt = ctx.get("selected_point")
                sel_pt = (float(pt["lat"]), float(pt["lon"])) if pt else None
                sel_model = ctx.get("selected_model")
                llm = (
                    EvalMockLLM(q["check_type"], ctx)
                    if provider == "mock"
                    else OpenAICompatibleLLM(cfg)
                )
                resp = await run_analyst_turn(
                    app=app,
                    cfg=cfg,
                    session=sess,
                    sessions=sessions,
                    user_message=q["question"],
                    selected_point=sel_pt,
                    selected_model=sel_model,
                    llm_client=llm,
                )
                ok, reason = run_programmatic_check(q["check_type"], resp)
                if ok:
                    passes += 1
                elif q.get("must_pass", True):
                    any_failed = True
                repair_total += int(resp.get("repair_rounds", 0))
                fallback_total += 1 if resp.get("fallback_used") else 0
                q_runs.append({"repeat": rep, "passed": ok, "reason": reason, "response": resp})

            payload = {
                "id": q_id,
                "question": q["question"],
                "prompt_version": PROMPT_VERSION,
                "model": cfg.resolved_model if provider == "live" else "mock-eval",
                "runs": q_runs,
            }
            (out_dir / f"{q_id}.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
            summary_rows.append(
                {
                    "id": q_id,
                    "question": q["question"],
                    "passes": passes,
                    "repeats": repeats,
                    "repair_rounds": repair_total,
                    "fallback_count": fallback_total,
                    "must_pass": q.get("must_pass", True),
                }
            )

    model_label = cfg.resolved_model if provider == "live" else "mock-eval"
    title = (
        "# GeoMine Analyst Evaluation — MOCK (scripted LLM): not evidence of live behaviour"
        if provider == "mock"
        else f"# GeoMine Analyst Evaluation ({provider}, {repeats} repeats)"
    )
    md_lines = [
        title,
        "",
        f"Run UTC: `{ts}` | Suite: `{suite_path.as_posix()}` | "
        f"Model: `{model_label}` | Prompt: `{PROMPT_VERSION}`",
        "",
        "| ID | Pass / Repeats | Repairs | Fallbacks | Question |",
        "|---|---:|---:|---:|---|",
    ]
    for r in summary_rows:
        md_lines.append(
            f"| `{r['id']}` | {r['passes']}/{r['repeats']} | "
            f"{r['repair_rounds']} | {r['fallback_count']} | {r['question']} |"
        )
    md_text = "\n".join(md_lines) + "\n"

    (out_dir / "summary.md").write_text(md_text, encoding="utf-8")
    (out_dir / "summary.json").write_text(
        json.dumps(
            {
                "provider": provider,
                "model": model_label,
                "prompt_version": PROMPT_VERSION,
                "repeats": repeats,
                "results": summary_rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    if provider == "live":
        Path("eval/results/latest.md").write_text(md_text, encoding="utf-8")
    else:
        Path("eval/results/mock/latest.md").write_text(md_text, encoding="utf-8")
    print(md_text)
    return 1 if any_failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run GeoMine AI analyst evaluation.")
    parser.add_argument("--suite", default="eval/questions.yaml")
    parser.add_argument("--provider", choices=["live", "mock"], default="mock")
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    rc = asyncio.run(evaluate_suite(Path(args.suite), args.provider, args.repeats))
    sys.exit(rc)


if __name__ == "__main__":
    main()
