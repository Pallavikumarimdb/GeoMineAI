"""Idempotent downloader for Geoscience Australia datasets."""

from __future__ import annotations

import hashlib
import json
import urllib.request
import zipfile
from pathlib import Path

from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TextColumn,
    TransferSpeedColumn,
)

from geomine.config import load_config

DATA_SOURCES = {
    "130587_00_1.zip": "https://d28rz98at9flks.cloudfront.net/130587/130587_00_1.zip",
    "149917_01_1.xlsx": "https://d28rz98at9flks.cloudfront.net/149917/149917_01_1.xlsx",
}


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file in chunks."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _download_with_progress(url: str, dest: Path) -> None:
    """Stream a URL to `dest` with a rich progress bar."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "GeoMine/0.1"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        total = int(resp.headers.get("Content-Length", 0)) or None
        with Progress(
            TextColumn("[bold blue]{task.fields[filename]}"),
            BarColumn(),
            DownloadColumn(),
            TransferSpeedColumn(),
        ) as progress:
            task = progress.add_task("download", filename=dest.name, total=total)
            with tmp.open("wb") as out:
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    progress.update(task, advance=len(chunk))
    tmp.replace(dest)


def find_gdb_path(raw_dir: Path) -> Path | None:
    """Return the first `.gdb` directory found under `raw_dir`, or None."""
    gdbs = find_all_gdb_paths(raw_dir)
    return gdbs[0] if gdbs else None


def find_all_gdb_paths(raw_dir: Path) -> list[Path]:
    """Return all `.gdb` directories found under `raw_dir`, sorted by name."""
    return sorted(p for p in raw_dir.rglob("*.gdb") if p.is_dir())


def run_download(force: bool = False) -> Path:
    """Download both GA files into `data/raw/`, verify checksums, and unzip the GDB."""
    cfg = load_config()
    raw_dir = cfg.paths.raw_dir
    raw_dir.mkdir(parents=True, exist_ok=True)
    checksum_path = raw_dir / "checksums.json"

    existing_checksums: dict[str, str] = {}
    if checksum_path.exists() and not force:
        try:
            existing_checksums = json.loads(checksum_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            existing_checksums = {}

    checksums: dict[str, str] = {}
    for filename, url in DATA_SOURCES.items():
        dest = raw_dir / filename
        if dest.exists() and not force and filename in existing_checksums:
            digest = sha256_file(dest)
            if digest == existing_checksums[filename]:
                print(f"[download] Cached {filename} (sha256={digest[:12]}...)")
                checksums[filename] = digest
                continue
        print(f"[download] Downloading {url} -> {dest}")
        _download_with_progress(url, dest)
        digest = sha256_file(dest)
        checksums[filename] = digest
        print(f"[download] Saved {filename} (sha256={digest[:12]}...)")

    checksum_path.write_text(json.dumps(checksums, indent=2), encoding="utf-8")

    # Unzip the file geodatabase package if not already extracted
    zip_path = raw_dir / "130587_00_1.zip"
    extract_dir = raw_dir / "130587_00_1"
    existing_gdb = find_gdb_path(raw_dir)
    if existing_gdb is not None and not force:
        print(f"[download] GDB already extracted at {existing_gdb}")
    else:
        print(f"[download] Extracting {zip_path} -> {extract_dir}")
        extract_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)
        existing_gdb = find_gdb_path(raw_dir)
        if existing_gdb is None:
            raise FileNotFoundError(f"No .gdb directory found after extracting {zip_path}")
        print(f"[download] Extracted GDB to {existing_gdb}")

    return raw_dir
