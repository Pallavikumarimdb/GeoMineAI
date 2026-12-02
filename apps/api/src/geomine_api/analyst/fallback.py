"""Deterministic fallback answer builder when LLM grounding repair fails."""

from __future__ import annotations

import json
from typing import Any

from geomine_api.analyst.tools import ToolCallRecord

_PROB_REFUSAL_KEYWORDS = ("probability", "probabilities", "tonnage", "economic")


def _needs_probability_refusal(user_message: str) -> bool:
    low = user_message.lower()
    return any(kw in low for kw in _PROB_REFUSAL_KEYWORDS)


def build_fallback_answer(records: list[ToolCallRecord], user_message: str = "") -> str:
    """Build a verified Markdown summary directly from successful tool outputs."""
    prefix = "I could not verify every figure in my draft, so here are the verified values:"
    lines: list[str] = []
    if _needs_probability_refusal(user_message):
        lines.append(
            "I cannot provide a probability of finding an economic mine or expected tonnage. "
            "GeoMine scores are a relative ranking, not a probability or resource estimate."
        )
    lines.append(prefix)
    seen_blocks: set[str] = set()

    for rec in records:
        if rec.status >= 400:
            continue
        try:
            data: Any = json.loads(rec.raw_output)
        except Exception:
            continue

        block_lines: list[str] = []
        if rec.name in ("explain_location", "get_cell_score") and isinstance(data, dict):
            score = data.get("score")
            pct = data.get("percentile")
            conf = data.get("confidence")
            cell_id = data.get("cell_id")
            block_lines.append(
                f"- **Cell `{cell_id}`** ({data.get('model')}): score **{score}**, "
                f"percentile **{pct}** (relative ranking, not a probability), "
                f"data coverage: **{conf}**."
            )
            cov = data.get("coverage") or {}
            silent = cov.get("evidence_bases_silent") or []
            if silent:
                block_lines.append(
                    f"- Silent evidence bases (reduced coverage): {', '.join(silent)}."
                )
            top = data.get("top_contributor") or {}
            if top.get("text"):
                block_lines.append(f"- Top contributor: {top['text']}.")

        elif rec.name == "find_targets" and isinstance(data, dict):
            targets = data.get("targets") or []
            block_lines.append(
                f"- **Found {data.get('n_returned', len(targets))} ranked target cells** "
                "(for follow-up study, not drilling advice):"
            )
            for t in targets[:5]:
                block_lines.append(
                    f"- **#{t.get('rank')} {t.get('district')}** ({t.get('lat')}, {t.get('lon')}): "
                    f"score **{t.get('score')}**, percentile **{t.get('percentile')}** "
                    f"— {t.get('reason')}"
                )

        elif rec.name == "get_validation_summary" and isinstance(data, dict):
            hl = data.get("headline") or {}
            block_lines.append(
                f"- **Validation ({hl.get('primary_model')})**: AUC **{hl.get('auc')}**, "
                f"Capture@10% **{hl.get('capture_10')}**, n={hl.get('n_deposits')} deposits "
                f"across {hl.get('n_blocks')} spatial blocks."
            )

        elif rec.name == "compare_regions" and isinstance(data, dict):
            ra = data.get("region_a") or {}
            rb = data.get("region_b") or {}
            block_lines.append(
                f"- **Comparison**: {ra.get('name')} mean score **{ra.get('score_mean')}** vs "
                f"{rb.get('name')} mean score **{rb.get('score_mean')}**."
            )

        if block_lines:
            block_key = "\n".join(block_lines)
            if block_key not in seen_blocks:
                seen_blocks.add(block_key)
                lines.extend(block_lines)

    if not seen_blocks:
        lines.append("- No verified tool outputs were available for this query.")

    return "\n".join(lines)
