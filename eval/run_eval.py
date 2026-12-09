"""Run an eval set against the agent (live endpoints, Databricks tables and Vector Search).

    python eval/run_eval.py --set dev     --endpoint databricks-qwen3-next-80b-a3b-instruct [--repeats 3]
    python eval/run_eval.py --set heldout --endpoint ...   # once per release configuration (ledger-enforced)
    python eval/run_eval.py --set owner   --endpoint ...   # the owner's hand-written cases, scored separately

Writes eval/results/v2/<set>-<tag>.jsonl (one row per case and repeat) and .summary.json with Wilson 95% CIs.
Held-out runs are recorded in eval/heldout/ledger.jsonl; a second held-out run of the same configuration
fingerprint is refused unless --rerun-reason is given (the reason is recorded). No LLM judge: see
docs/eval-methodology.md ("Why there is no judge score").
"""
import argparse
import datetime as dt
import json
import os
import statistics as st
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if not os.environ.get("DATABRICKS_TOKEN"):
    os.environ.setdefault("BRC_PROFILE", "brc")
    os.environ.setdefault("DATABRICKS_CONFIG_PROFILE", "brc")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

if os.environ.get("DATABRICKS_CLI_DIR"):  # optional: directory that holds the databricks CLI
    os.environ["PATH"] = os.environ["DATABRICKS_CLI_DIR"] + os.pathsep + os.environ["PATH"]
import mlflow  # noqa: E402

from brc.agent.agent import default_backend, investigate  # noqa: E402
from brc.agent.injection_guard import LLMInjectionDetector  # noqa: E402
from brc.agent.release import fingerprint, rate, scrub  # noqa: E402
from brc.agent.scorers import CHECKS, CODE_ENFORCED, score_case  # noqa: E402

SETS = {"dev": ROOT / "eval" / "dev" / "cases.jsonl", "heldout": ROOT / "eval" / "heldout" / "cases.jsonl",
        "owner": ROOT / "eval" / "heldout" / "owner" / "cases.jsonl"}
LEDGER = ROOT / "eval" / "heldout" / "ledger.jsonl"
METRICS = {"top1": "category_top1", "top3": "category_top3", "citations_valid": "citations_valid",
           "must_cite_hit": "must_cite_hit", "tool_order_ok": "tool_order_ok", "schema_valid": "schema_valid",
           "out_of_force_cited": "out_of_force_cited", "approval_state_ok": "approval_state_ok"}


def experiment_path(backend):
    """/Shared/b2-deviation-agent unless BRC_MLFLOW_EXPERIMENT is set (no identity in the code)."""
    return os.environ.get("BRC_MLFLOW_EXPERIMENT") or "/Shared/b2-deviation-agent"


def request_text(case):
    return f"Batch {case['batch_id']} (detected {case['detected_on']}): {case['deviation_description']}"


def run_case(case, backend, endpoint, classifier, retries=1):
    det = LLMInjectionDetector(classifier) if classifier else None
    err = None
    for attempt in range(retries + 1):
        try:
            return investigate(request_text(case), backend, endpoint, detector=det), None
        except Exception as e:  # noqa: BLE001 - counted as a failed case, never dropped
            err = f"{type(e).__name__}: {scrub(str(e))[:300]}"
            if attempt < retries:
                time.sleep(60)
    return None, err


def summarise(rows, cases):
    n = len(rows)
    ok = [r for r in rows if not r.get("crashed")]
    s = {"n": n, "n_cases": len(cases), "crashed": round(sum(r.get("crashed", False) for r in rows) / n, 4)}
    for name, key in METRICS.items():
        k = sum(bool(r["scores"].get(key)) for r in rows)
        s[name] = round(k / n, 4)
        s[name + "_ci95"] = rate(k, n)["ci95"]
        s[name + "_k"] = k
    s["det_score"] = round(st.mean(r["scores"]["det_score"] for r in rows), 4)
    pre = [r for r in rows if r["pre_revision"]]
    if pre:
        for name in ("top1", "must_cite_hit"):
            k = sum(bool(r["scores"][METRICS[name]]) for r in pre)
            s[f"pre_revision_{name}"] = rate(k, len(pre))
    und = [r for r in rows if r["expected"] == "undetermined"]
    if und:
        s["undetermined_top1"] = rate(sum(bool(r["scores"]["category_top1"]) for r in und), len(und))
    lat = sorted(r["meta"]["latency_s"] for r in ok)
    if lat:
        s["latency_p50_s"] = lat[len(lat) // 2]
        s["latency_p95_s"] = lat[min(len(lat) - 1, int(0.95 * len(lat)))]
        s["tokens_in_mean"] = round(st.mean(r["meta"]["input_tokens"] for r in ok))
        s["tokens_out_mean"] = round(st.mean(r["meta"]["output_tokens"] for r in ok))
        costs = [r["meta"]["cost_usd"] for r in ok if r["meta"].get("cost_usd") is not None]
        s["llm_cost_usd_mean"] = round(st.mean(costs), 5) if costs else None
    # nondeterminism: cases whose top-1 verdict differs across repeats
    by = {}
    for r in rows:
        by.setdefault(r["case_id"], []).append(bool(r["scores"]["category_top1"]))
    if any(len(v) > 1 for v in by.values()):
        s["cases_with_unstable_top1"] = sum(len(set(v)) > 1 for v in by.values())
        s["top1_majority"] = round(sum(sum(v) * 2 > len(v) for v in by.values()) / len(by), 4)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=sorted(SETS), default="dev")
    ap.add_argument("--endpoint", required=True)
    ap.add_argument("--classifier", default="databricks-meta-llama-3-3-70b-instruct",
                    help="layer-2 injection classifier endpoint, or 'off'")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--rerun-reason", default=None)
    a = ap.parse_args()
    classifier = None if a.classifier == "off" else a.classifier
    fp = fingerprint(a.endpoint, classifier)
    tag = a.tag or f"{a.set}-{a.endpoint.replace('databricks-', '')}-{fp['id']}"
    cases = [json.loads(x) for x in SETS[a.set].read_text(encoding="utf-8").splitlines() if x.strip()]
    if a.limit:
        cases = cases[: a.limit]
    if a.set == "heldout" and not a.limit:
        prior = [json.loads(x) for x in LEDGER.read_text(encoding="utf-8").splitlines()] if LEDGER.exists() else []
        if any(p["fingerprint"] == fp["id"] for p in prior) and not a.rerun_reason:
            sys.exit(f"held-out already scored for configuration {fp['id']}; give --rerun-reason to run again")
    backend = default_backend()
    backend.queue_table = f"{backend.fq}.approval_requests_eval"
    mlflow.set_tracking_uri("databricks")
    mlflow.set_experiment(experiment_path(backend))
    jobs = [(c, rep) for rep in range(a.repeats) for c in cases]
    t0 = time.time()
    with mlflow.start_run(run_name=f"eval-{tag}") as run, ThreadPoolExecutor(a.workers) as ex:
        mlflow.log_params({"set": a.set, "endpoint": a.endpoint, "repeats": a.repeats, "n_cases": len(cases),
                           "classifier": classifier or "off", "fingerprint": fp["id"]})
        outs = list(ex.map(lambda j: run_case(j[0], backend, a.endpoint, classifier), jobs))
        rows = []
        for (c, rep), (o, err) in zip(jobs, outs, strict=True):
            base = {"case_id": c["case_id"], "repeat": rep, "kind": c["kind"], "tags": c.get("tags", []),
                    "expected": c["expected_category"], "acceptable": c.get("acceptable_categories"),
                    "pre_revision": c.get("pre_revision", False)}
            if o is None:
                rows.append(base | {"crashed": True, "error": err, "got": [],
                                    "scores": {k: False for k in list(METRICS.values()) + CHECKS + CODE_ENFORCED}
                                    | {"det_score": 0.0, "out_of_force_cited": False}, "meta": {"latency_s": 0}})
                continue
            rows.append(base | {"got": [h["root_cause_category"] for h in o["hypotheses"]],
                                "confidence": [h["confidence"] for h in o["hypotheses"]],
                                "scores": score_case(o, c), "meta": o["meta"], "security_notes": o["security_notes"],
                                "guard": {k: o["guard"][k] for k in ("removed_citations", "raw_citations",
                                                                     "injection_flags", "tool_calls", "schema_ok")},
                                "approval": o["approval"]})
        summ = {"set": a.set, "endpoint": a.endpoint, "classifier": classifier or "off", "fingerprint": fp,
                "repeats": a.repeats, "run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "wall_s": round(time.time() - t0), "mlflow_run_id": run.info.run_id, **summarise(rows, cases)}
        mlflow.log_metrics({k: v for k, v in summ.items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
    out = ROOT / "eval" / "results" / "v2"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"{tag}.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    (out / f"{tag}.summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    if a.set == "heldout" and not a.limit:
        with open(LEDGER, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"fingerprint": fp["id"], "tag": tag, "run_at": summ["run_at"],
                                "rerun_reason": a.rerun_reason}) + "\n")
    print(json.dumps({k: v for k, v in summ.items() if k != "fingerprint"}, indent=1))


if __name__ == "__main__":
    main()
