"""Latency benchmark for /cell on 2,000 random valid study-area points (Phase 7.5)."""

from __future__ import annotations

import time

import numpy as np
from fastapi.testclient import TestClient

from geomine_api.main import create_app


def main() -> None:
    app = create_app()
    rng = np.random.default_rng(42)
    t0 = time.perf_counter()
    with TestClient(app) as client:
        startup_s = time.perf_counter() - t0
        st = client.app.state.store
        idx = rng.integers(0, st.n_valid, size=2000)
        lats = st.lat[idx]
        lons = st.lon[idx]

        # Warm-up
        for i in range(20):
            client.get("/cell", params={"lat": float(lats[i]), "lon": float(lons[i])})

        latencies_ms: list[float] = []
        for lat, lon in zip(lats, lons, strict=False):
            t_start = time.perf_counter()
            r = client.get("/cell", params={"lat": float(lat), "lon": float(lon)})
            assert r.status_code == 200
            latencies_ms.append((time.perf_counter() - t_start) * 1000.0)

    arr = np.array(latencies_ms)
    print(f"Startup: {startup_s:.2f}s | n=2000 /cell requests")
    print(
        f"p50={np.percentile(arr, 50):.2f} ms | "
        f"p95={np.percentile(arr, 95):.2f} ms | "
        f"p99={np.percentile(arr, 99):.2f} ms"
    )


if __name__ == "__main__":
    main()
