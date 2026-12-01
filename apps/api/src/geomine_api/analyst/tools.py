"""LLM tool schemas and internal ASGI HTTP tool executor."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import FastAPI

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_cell_score",
            "description": (
                "Get the prospectivity score, study-area percentile, 4 component scores, and "
                "data-coverage confidence at a lat/lon coordinate. Never includes GA comparison "
                "maps. Use for quick score lookups; use explain_location when drivers or GA "
                "comparisons are needed. Do NOT use for drilling, grades, tonnage, tenure, or "
                "probabilities."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "lat": {
                        "type": "number",
                        "description": "WGS84/GDA94 latitude (negative in Australia)",
                    },
                    "lon": {"type": "number", "description": "WGS84/GDA94 longitude"},
                    "model": {
                        "type": "string",
                        "enum": ["baseline", "logreg"],
                        "default": "baseline",
                        "description": (
                            "Primary is 'baseline'. 'logreg' is an uncalibrated model index "
                            "trained on positive-unlabelled data, NOT a probability."
                        ),
                    },
                },
                "required": ["lat", "lon"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "explain_location",
            "description": (
                "Get full explanation for a lat/lon cell: score, percentile, components, "
                "top_contributor, up to 3 active top_drivers (fewer than 3 when fewer than 3 "
                "families have value > 0; baseline lift is non-negative log-score gain above "
                "floor), limiting_factors (silent families in lowest-scoring components), "
                "evidence-base coverage (present/silent), nearest known deposit, caveats, and GA "
                "map comparison. Use whenever explaining why a cell scores high/low, checking "
                "coverage, or comparing against GA maps. Do NOT use for drilling or resource "
                "estimates."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "lat": {"type": "number", "description": "WGS84/GDA94 latitude"},
                    "lon": {"type": "number", "description": "WGS84/GDA94 longitude"},
                    "model": {
                        "type": "string",
                        "enum": ["baseline", "logreg"],
                        "default": "baseline",
                    },
                },
                "required": ["lat", "lon"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_targets",
            "description": (
                "Find top-ranked non-overlapping exploration target cells filtered by distance "
                "from known deposits, inter-target spacing, optional bbox, and minimum coverage. "
                "Targets are ranked cells for follow-up study, NOT drill recommendations. Do NOT "
                "use for drill budgets or assays."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "n": {"type": "integer", "minimum": 1, "maximum": 50, "default": 5},
                    "min_km_from_known": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 200,
                        "default": 10,
                    },
                    "min_spacing_km": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 200,
                        "default": 20,
                    },
                    "bbox": {
                        "type": ["string", "null"],
                        "description": "Optional WGS84 bbox: 'minlon,minlat,maxlon,maxlat'",
                    },
                    "min_confidence": {
                        "type": "string",
                        "enum": ["any", "medium", "high"],
                        "default": "any",
                    },
                    "model": {
                        "type": "string",
                        "enum": ["baseline", "logreg"],
                        "default": "baseline",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_regions",
            "description": (
                "Compare prospectivity statistics between two geographic regions (each specified "
                "by either {name, bbox: [minlon, minlat, maxlon, maxlat]} or {name, lat, lon, "
                "radius_km}). Echoes each region's resolved definition so it can be stated in the "
                "answer."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "region_a": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "bbox": {
                                "type": "array",
                                "items": {"type": "number"},
                                "minItems": 4,
                                "maxItems": 4,
                            },
                            "lat": {"type": "number"},
                            "lon": {"type": "number"},
                            "radius_km": {"type": "number"},
                        },
                    },
                    "region_b": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "bbox": {
                                "type": "array",
                                "items": {"type": "number"},
                                "minItems": 4,
                                "maxItems": 4,
                            },
                            "lat": {"type": "number"},
                            "lon": {"type": "number"},
                            "radius_km": {"type": "number"},
                        },
                    },
                    "model": {
                        "type": "string",
                        "enum": ["baseline", "logreg"],
                        "default": "baseline",
                    },
                },
                "required": ["region_a", "region_b"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_validation_summary",
            "description": (
                "Get model validation metrics (spatial block CV AUC, capture@5/10/20, 50 km "
                "buffered CV, leave-one-district-out, n deposits, n blocks, limitations). Use "
                "when asked how well the model works or how it compares to GA maps in validation."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_places",
            "description": (
                "List reference towns in the study area with approximate lat/lon centres (e.g. "
                "Tennant Creek, Cloncurry, Mount Isa). Note that returned coordinates are "
                "approximate town centres."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_known_deposits",
            "description": (
                "List known IOCG deposits in the study area (name, type, district, lat, lon). "
                "Does NOT contain grades, tonnage, reserves, or drilling data."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

TOOL_NAMES = frozenset(t["function"]["name"] for t in TOOL_SCHEMAS)


@dataclass
class ToolCallRecord:
    name: str
    arguments: dict[str, Any]
    endpoint: str
    status: int
    duration_ms: float
    raw_output: str

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "arguments": self.arguments,
            "endpoint": self.endpoint,
            "status": self.status,
            "duration_ms": self.duration_ms,
        }


class ToolExecutor:
    """Executes LLM tool calls through the real FastAPI ASGI app."""

    def __init__(self, app: FastAPI) -> None:
        self.app = app

    async def execute(self, name: str, arguments_raw: str) -> ToolCallRecord:
        t0 = time.perf_counter()
        try:
            args = json.loads(arguments_raw) if arguments_raw.strip() else {}
            if not isinstance(args, dict):
                raise ValueError("Tool arguments must be a JSON object.")
        except Exception as exc:
            err_json = json.dumps(
                {
                    "error": {
                        "code": "invalid_arguments",
                        "message": f"Malformed JSON arguments: {exc}",
                    }
                }
            )
            return ToolCallRecord(
                name=name,
                arguments={},
                endpoint="invalid",
                status=400,
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                raw_output=err_json,
            )

        if name not in TOOL_NAMES:
            err_json = json.dumps(
                {
                    "error": {
                        "code": "unknown_tool",
                        "message": f"Unknown tool '{name}'. Available: {sorted(TOOL_NAMES)}",
                    }
                }
            )
            return ToolCallRecord(
                name=name,
                arguments=args,
                endpoint="unknown",
                status=404,
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                raw_output=err_json,
            )

        transport = httpx.ASGITransport(app=self.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://internal") as client:
            endpoint, resp = await self._dispatch(client, name, args)

        compact = self._compact_output(name, resp)
        return ToolCallRecord(
            name=name,
            arguments=args,
            endpoint=endpoint,
            status=resp.status_code,
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            raw_output=compact,
        )

    async def _dispatch(
        self, client: httpx.AsyncClient, name: str, args: dict[str, Any]
    ) -> tuple[str, httpx.Response]:
        if name == "get_cell_score":
            params = {
                k: v for k, v in args.items() if k in ("lat", "lon", "model") and v is not None
            }
            return "GET /cell", await client.get("/cell", params=params)
        if name == "explain_location":
            params = {
                k: v for k, v in args.items() if k in ("lat", "lon", "model") and v is not None
            }
            return "GET /explain", await client.get("/explain", params=params)
        if name == "find_targets":
            allowed = (
                "n",
                "min_km_from_known",
                "min_spacing_km",
                "bbox",
                "min_confidence",
                "model",
            )
            params = {k: v for k, v in args.items() if k in allowed and v is not None}
            return "GET /targets", await client.get("/targets", params=params)
        if name == "compare_regions":
            return "POST /compare", await client.post("/compare", json=args)
        if name == "get_validation_summary":
            return "GET /meta", await client.get("/meta")
        if name == "list_places":
            return "GET /places", await client.get("/places")
        if name == "list_known_deposits":
            return "GET /deposits", await client.get("/deposits")
        raise RuntimeError(f"Unhandled tool {name}")

    @staticmethod
    def _compact_output(name: str, resp: httpx.Response) -> str:
        try:
            data = resp.json()
        except Exception:
            return resp.text

        if resp.status_code >= 400:
            return json.dumps(data, separators=(",", ":"))

        if name == "explain_location" and isinstance(data, dict):
            contrib = data.get("contributions")
            if isinstance(contrib, dict):
                contrib = {k: v for k, v in contrib.items() if k != "families"}
                data = {**data, "contributions": contrib}
            return json.dumps(data, separators=(",", ":"))

        if name == "get_validation_summary" and isinstance(data, dict):
            val = data.get("validation") or {}
            reduced = {
                "counts": data.get("counts"),
                "headline": val.get("headline"),
                "pooled": val.get("pooled"),
                "buffered_50km": val.get("buffered_50km"),
                "lodo": val.get("lodo"),
                "limitations": data.get("limitations"),
            }
            return json.dumps(reduced, separators=(",", ":"))

        if name == "list_known_deposits" and isinstance(data, dict):
            feats = data.get("features") or []
            compact_deps = []
            for f in feats:
                coords = (f.get("geometry") or {}).get("coordinates") or [None, None]
                props = f.get("properties") or {}
                compact_deps.append(
                    {
                        "name": props.get("name"),
                        "type": props.get("type"),
                        "district": props.get("district"),
                        "lat": coords[1],
                        "lon": coords[0],
                    }
                )
            return json.dumps(
                {"count": len(compact_deps), "deposits": compact_deps},
                separators=(",", ":"),
            )

        return json.dumps(data, separators=(",", ":"))
