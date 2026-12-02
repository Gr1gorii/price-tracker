"""Latency of the scoring API, measured in process (no network).

    uv run --group ml python -m bfp.ml.bench [--n 500]

Reports p50, p95 and p99 for a single /score request and for /score/batch with 100 pages.
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
from fastapi.testclient import TestClient

from bfp.ml.serve import app

PAGE = {"shop": "notino", "category": "beauty", "price": 15.12, "previous_price": 18.9, "low30_shown": 13.4}


def timed(fn, n):
    fn()  # warm up: loads the model
    t = []
    for _ in range(n):
        s = time.perf_counter()
        fn()
        t.append((time.perf_counter() - s) * 1000)
    q = np.percentile(t, [50, 95, 99])
    return {"p50_ms": round(float(q[0]), 2), "p95_ms": round(float(q[1]), 2), "p99_ms": round(float(q[2]), 2), "requests": n}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=500)
    n = ap.parse_args(argv).n
    c = TestClient(app)
    batch = [PAGE] * 100
    res = {"single": timed(lambda: c.post("/score", json=PAGE), n),
           "batch_of_100": timed(lambda: c.post("/score/batch", json=batch), max(n // 10, 20))}
    res["batch_of_100"]["ms_per_page_p50"] = round(res["batch_of_100"]["p50_ms"] / 100, 3)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
