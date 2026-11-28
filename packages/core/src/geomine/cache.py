"""Simple step caching based on input file fingerprints and config hash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def file_fingerprint(path: Path) -> str:
    """Fast fingerprint using file size and mtime (avoids hashing huge files repeatedly)."""
    if not path.exists():
        return "missing"
    stat = path.stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"


def compute_step_key(config_hash: str, inputs: list[Path], extra: str = "") -> str:
    """Compute a deterministic cache key for a pipeline step."""
    h = hashlib.sha256()
    h.update(config_hash.encode("utf-8"))
    h.update(extra.encode("utf-8"))
    for p in sorted(inputs, key=lambda x: str(x)):
        h.update(f"{p.name}={file_fingerprint(p)}".encode())
    return h.hexdigest()[:16]


def is_step_cached(
    cache_dir: Path,
    step_name: str,
    step_key: str,
    outputs: list[Path],
    force: bool = False,
) -> bool:
    """Return True if the step can be skipped (outputs exist and cache key matches)."""
    if force:
        return False
    marker = cache_dir / f"{step_name}.json"
    if not marker.exists():
        return False
    if not all(p.exists() for p in outputs):
        return False
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        return data.get("step_key") == step_key
    except (json.JSONDecodeError, OSError):
        return False


def write_step_cache(cache_dir: Path, step_name: str, step_key: str) -> None:
    """Persist the step cache marker after successful completion."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    marker = cache_dir / f"{step_name}.json"
    marker.write_text(json.dumps({"step_key": step_key}, indent=2), encoding="utf-8")
