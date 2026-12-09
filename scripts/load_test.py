#!/usr/bin/env python
"""Light, quota-aware load test for the two Databricks serving endpoints.

    python scripts/load_test.py b1 --n 50 --concurrency 5     # brc-tablet-assay (soft sensor)
    python scripts/load_test.py b2 --n 5                      # brc-deviation-agent (sequential, slow and token-costly)

The first request is sent alone and timed as the cold start (the endpoints scale to zero); the
remaining requests are reported separately as warm. Credentials come from the Databricks CLI
profile (BRC_PROFILE, default "brc") through the Databricks SDK. Nothing is written to the repo
except the JSON you ask for with --out.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = os.environ.get("BRC_PROFILE", "brc")
B2_PROMPTS = [
    "Batch B26-0128: NIR assay alarm on Line 1. Investigate the likely root cause.",
    "Batch B26-0110: hardness out of trend on the press. Investigate the likely root cause.",
    "Batch B26-0125: NIR assay alarm on Line 2 after a spectrometer change. Investigate.",
    "Batch B26-0105: assay result near the lower limit. Investigate the likely root cause.",
    "Batch B26-0120: weight variation alarm. Investigate the likely root cause.",
]


def client(timeout: float = 600.0):
    """Databricks SDK client on the CLI profile. The SDK handles OAuth; this script never sees a token."""
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.core import Config

    return WorkspaceClient(config=Config(profile=PROFILE, http_timeout_seconds=int(timeout)))


def b1_payloads(n: int) -> list[dict]:
    """Real tablet spectra from instrument 1 of the held-out test set (needs scripts/get_data.sh)."""
    from brc.data import DEFAULT_PATH, load_tidy, select

    x = select(load_tidy(ROOT / DEFAULT_PATH), "test", 1)[0]
    return [{"inputs": [x[i % len(x)].tolist()]} for i in range(n)]


def b2_payloads(n: int) -> list[dict]:
    return [{"input": [{"role": "user", "content": B2_PROMPTS[i % len(B2_PROMPTS)]}]} for i in range(n)]


def call(w, endpoint: str, payload: dict, _timeout: float = 0) -> dict:
    t0 = time.perf_counter()
    try:
        w.api_client.do("POST", f"/serving-endpoints/{endpoint}/invocations", body=payload)
        return {"seconds": time.perf_counter() - t0, "status": 200, "ok": True, "error": None}
    except Exception as e:  # noqa: BLE001 - every failure is a data point for the report
        return {"seconds": time.perf_counter() - t0, "status": getattr(e, "error_code", None), "ok": False,
                "error": f"{type(e).__name__}: {str(e)[:160]}"}


def pct(values: list[float], q: float) -> float:
    s = sorted(values)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def summarise(rows: list[dict]) -> dict:
    ok = [r["seconds"] for r in rows if r["ok"]]
    out = {"requests": len(rows), "errors": len(rows) - len(ok),
           "error_samples": sorted({str(r["error"]) for r in rows if not r["ok"]})[:3]}
    if ok:
        out.update(p50_s=round(pct(ok, 0.5), 3), p95_s=round(pct(ok, 0.95), 3), mean_s=round(statistics.fmean(ok), 3),
                   min_s=round(min(ok), 3), max_s=round(max(ok), 3))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("which", choices=["b1", "b2"])
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--concurrency", type=int, default=5)
    ap.add_argument("--timeout", type=float, default=600.0)
    ap.add_argument("--out", help="write the summary JSON here")
    a = ap.parse_args()
    endpoint, payloads = (("brc-tablet-assay", b1_payloads(a.n + 1)) if a.which == "b1"
                          else ("brc-deviation-agent", b2_payloads(a.n)))
    w = client(a.timeout)
    result: dict = {"endpoint": endpoint, "concurrency": a.concurrency if a.which == "b1" else 1,
                    "date": time.strftime("%Y-%m-%d %H:%M:%S")}
    if a.which == "b1":
        cold = call(w, endpoint, payloads[0], a.timeout)       # may include scale-from-zero
        result["first_request"] = cold
        print(f"first request: {cold['seconds']:.1f}s status={cold['status']}", flush=True)
        t0 = time.perf_counter()
        with ThreadPoolExecutor(a.concurrency) as ex:
            rows = list(ex.map(lambda p: call(w, endpoint, p, a.timeout), payloads[1:]))
        wall = time.perf_counter() - t0
        result.update(warm=summarise(rows), wall_s=round(wall, 2), throughput_rps=round(len(rows) / wall, 2))
    else:
        rows = []
        for i, p in enumerate(payloads):
            rows.append(call(w, endpoint, p, a.timeout))
            print(f"call {i + 1}: {rows[-1]['seconds']:.1f}s status={rows[-1]['status']}", flush=True)
        result["first_request_is_cold_start_candidate"] = rows[0]
        result["all_calls"] = summarise(rows)
        if len(rows) > 1:
            result["without_first"] = summarise(rows[1:])
    print(json.dumps(result, indent=1))
    if a.out:
        Path(a.out).write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
