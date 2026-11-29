"""Strict numeric groundedness checker for the GeoMine AI analyst."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

_NUMBER_WORDS: dict[str, int] = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
}

_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_CELL_ID_RE = re.compile(r"\bc_\d+_\d+\b")
_FAMILY_CODE_RE = re.compile(r"\b(?:S[1-6]|D[1-3]|P[1-4]|T1[abc]|T2|T3)\b")
_SEMVER_RE = re.compile(r"\bv?\d+\.\d+\.\d+\b", re.IGNORECASE)
_GA_VER_RE = re.compile(r"\bGA-\d+\b", re.IGNORECASE)
_LIST_MARKER_RE = re.compile(r"(?m)^\s*\d+[.)]\s+")
_WORD_RE = re.compile(r"\b(" + "|".join(_NUMBER_WORDS.keys()) + r")\b", re.IGNORECASE)
_RANGE_SEP_RE = re.compile(r"(?<=\d)[-\u2013](?=\d)")
_NUM_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_])(-?\d{1,3}(?:,\d{3})+|-?\d+)(?:\.(\d+))?"
    r"(?!\.\d)(?=(?:st|nd|rd|th)\b|km\b|[^A-Za-z0-9_]|$)",
    re.IGNORECASE,
)


@dataclass
class GroundednessResult:
    checked: bool
    passed: bool
    n_numbers: int
    ungrounded_numbers: list[str]
    notes: str = ""


def _collect_json_numbers(obj: Any, out: set[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.add(float(obj))
        return
    if isinstance(obj, str):
        for _, v, _ in extract_numbers(obj):
            out.add(v)
        return
    if isinstance(obj, list):
        out.add(float(len(obj)))
        for item in obj:
            _collect_json_numbers(item, out)
        return
    if isinstance(obj, dict):
        for v in obj.values():
            _collect_json_numbers(v, out)


def extract_numbers(text: str) -> list[tuple[str, float, int]]:
    """Extract (raw_token, float_value, decimal_places) from prose."""
    cleaned = text.replace("\u2212", "-")
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = _CELL_ID_RE.sub(" ", cleaned)
    cleaned = _FAMILY_CODE_RE.sub(" ", cleaned)
    cleaned = _SEMVER_RE.sub(" ", cleaned)
    cleaned = _GA_VER_RE.sub(" ", cleaned)
    cleaned = _LIST_MARKER_RE.sub(" ", cleaned)
    cleaned = _WORD_RE.sub(lambda m: str(_NUMBER_WORDS[m.group(1).lower()]), cleaned)
    cleaned = _RANGE_SEP_RE.sub(" ", cleaned)

    found: list[tuple[str, float, int]] = []
    for m in _NUM_TOKEN_RE.finditer(cleaned):
        int_part = m.group(1).replace(",", "")
        frac_part = m.group(2)
        raw = m.group(0)
        num_str = f"{int_part}.{frac_part}" if frac_part is not None else int_part
        decimals = len(frac_part) if frac_part is not None else 0
        try:
            val = float(num_str)
        except ValueError:
            continue
        found.append((raw, val, decimals))
    return found


def _matches_tool_value(val: float, decimals: int, tool_val: float) -> bool:
    tol = 0.5 * (10.0 ** (-decimals)) + 1e-12
    candidates = [tool_val]
    if -1.0 <= tool_val <= 1.0:
        candidates.append(tool_val * 100.0)
    for cand in candidates:
        if abs(val - cand) <= tol:
            return True
        if decimals == 0 and round(cand) == val:
            return True
        if decimals > 0 and round(cand, decimals) == val:
            return True
    return False


def check_groundedness(
    answer: str,
    tool_outputs: list[str],
    user_messages: list[str] | None = None,
    selected_point: tuple[float, float] | None = None,
) -> GroundednessResult:
    """Verify every number in `answer` appears in tool outputs or user/context inputs."""
    allowed: set[float] = set()
    for raw_out in tool_outputs:
        try:
            parsed = json.loads(raw_out)
            _collect_json_numbers(parsed, allowed)
        except Exception:
            for _, v, _ in extract_numbers(raw_out):
                allowed.add(v)

    for umsg in user_messages or []:
        for _, v, _ in extract_numbers(umsg):
            allowed.add(v)

    if selected_point is not None:
        allowed.add(float(selected_point[0]))
        allowed.add(float(selected_point[1]))

    extracted = extract_numbers(answer)
    ungrounded: list[str] = []
    for raw, val, dec in extracted:
        if not any(_matches_tool_value(val, dec, t) for t in allowed):
            ungrounded.append(raw)

    passed = len(ungrounded) == 0
    notes = (
        "All figures verified against tool outputs."
        if passed
        else f"Ungrounded figures detected: {', '.join(ungrounded)}"
    )
    return GroundednessResult(
        checked=True,
        passed=passed,
        n_numbers=len(extracted),
        ungrounded_numbers=ungrounded,
        notes=notes,
    )
