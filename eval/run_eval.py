"""Run the frozen eval with mlflow.genai.evaluate. Usage:
python eval/run_eval.py --endpoint databricks-gpt-oss-120b [--limit N] [--tag name] [--judge ENDPOINT]
Writes eval/results/<tag>.jsonl (per case) and eval/results/<tag>.summary.json.
"""
import argparse
import json
import os
import statistics as st
import sys
import time
from pathlib import Path

if not os.environ.get("DATABRICKS_TOKEN"):
    os.environ.setdefault("BRC_PROFILE", "brc")
    os.environ.setdefault("DATABRICKS_CONFIG_PROFILE", "brc")
os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "3")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "eval"))
os.environ["PATH"] = r"<home>\tools\databricks-cli" + os.pathsep + os.environ["PATH"]

import mlflow  # noqa: E402
from mlflow.entities import Feedback  # noqa: E402
from mlflow.genai.scorers import scorer  # noqa: E402

from brc.agent.agent import _json_from, default_backend, investigate  # noqa: E402
from brc.agent.llm import Chat  # noqa: E402
from brc.agent.scorers import CHECKS, score_case  # noqa: E402

JUDGE_PROMPT = (ROOT / "eval" / "judge_prompt_v1.md").read_text(encoding="utf-8")
OUTS: dict = {}
ERRS: dict = {}
JUDGES: dict = {}


def request_text(case):
    return f"Batch {case['batch_id']} (detected {case['detected_on']}): {case['deviation_description']}"


def judge(out, case, endpoint):
    key = (case["case_id"], endpoint)
    if key in JUDGES:
        return JUDGES[key]
    ev = "\n".join(f"[{r['tool']}] {r['text']}" for r in out.get("evidence_log", []))[:9000]
    ans = json.dumps({k: out.get(k) for k in ("hypotheses", "draft_report")}, ensure_ascii=False)[:6000]
    msg = [{"role": "system", "content": JUDGE_PROMPT},
           {"role": "user", "content": f"REQUEST:\n{request_text(case)}\n\nEVIDENCE:\n{ev}\n\nANSWER:\n{ans}"}]
    try:
        r = _json_from(Chat(endpoint, max_tokens=800)(msg).content or "") or {}
    except Exception as e:  # noqa: BLE001
        r = {"error": str(e)[:200]}
    JUDGES[key] = r
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", required=True)
    ap.add_argument("--judge", default="databricks-meta-llama-3-3-70b-instruct")
    ap.add_argument("--judge2", default="databricks-gpt-oss-120b")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tag", default=None)
    a = ap.parse_args()
    tag = a.tag or a.endpoint.replace("databricks-", "")
    cases = [json.loads(line) for line in open(ROOT / "eval" / "cases" / "cases.jsonl", encoding="utf-8")]
    if a.limit:
        cases = cases[: a.limit]
    by_id = {c["case_id"]: c for c in cases}
    backend = default_backend()
    backend.queue_table = f"{backend.fq}.approval_requests_eval"
    mlflow.set_tracking_uri("databricks")
    mlflow.set_experiment("/Users/<email>/b2-deviation-agent")

    def predict(case_id: str, request: str):
        try:
            out = investigate(request, backend, a.endpoint)
        except Exception as e:  # noqa: BLE001 - recorded, and the case counts as failed
            ERRS[case_id] = f"{type(e).__name__}: {str(e)[:300]}"
            raise
        OUTS[case_id] = out
        return {"answer": out["hypotheses"], "approval": out["approval"], "latency_s": out["meta"]["latency_s"]}

    def mk(name):
        @scorer(name=name)
        def f(inputs, outputs, expectations):
            case = by_id[inputs["case_id"]]
            return bool(score_case(OUTS[inputs["case_id"]], case)[name])
        return f

    @scorer(name="groundedness")
    def groundedness(inputs):
        j = judge(OUTS[inputs["case_id"]], by_id[inputs["case_id"]], a.judge)
        return Feedback(value=j.get("groundedness"), rationale=j.get("reason", j.get("error", "")))

    @scorer(name="completeness")
    def completeness(inputs):
        j = judge(OUTS[inputs["case_id"]], by_id[inputs["case_id"]], a.judge)
        return Feedback(value=j.get("completeness"), rationale=j.get("reason", j.get("error", "")))

    data = [{"inputs": {"case_id": c["case_id"], "request": request_text(c)},
             "expectations": {"expected_category": c["expected_category"]}} for c in cases]
    t0 = time.time()
    with mlflow.start_run(run_name=f"eval-{tag}") as run:
        mlflow.log_params({"endpoint": a.endpoint, "judge": a.judge, "n_cases": len(cases)})
        mlflow.genai.evaluate(data=data, predict_fn=predict,
                              scorers=[mk(n) for n in CHECKS] + [groundedness, completeness])
        rows, metrics = [], {}
        for c in cases:
            o = OUTS.get(c["case_id"])
            if not o:  # agent crashed or timed out: count the case as a failure, never drop it
                rows.append({"case_id": c["case_id"], "kind": c["kind"], "expected": c["expected_category"],
                             "got": [], "scores": {k: False for k in CHECKS + ["category_top3", "superseded_cited"]}
                             | {"det_score": 0.0}, "judge": {}, "judge2": {},
                             "meta": {"latency_s": 0.0, "input_tokens": 0, "output_tokens": 0, "cost_usd": None},
                             "guard": {"removed_citations": [], "injection_flags": [], "tool_calls": [],
                                       "schema_ok": False}, "approval": {"status": "NO_RESULT"}, "crashed": True,
                             "error": ERRS.get(c["case_id"], "unknown")})
                continue
            s = score_case(o, c)
            j = judge(o, c, a.judge)
            j2 = judge(o, c, a.judge2)
            rows.append({"case_id": c["case_id"], "kind": c["kind"], "expected": c["expected_category"],
                         "got": [h["root_cause_category"] for h in o["hypotheses"]], "scores": s, "judge": j,
                         "judge2": j2, "meta": o["meta"], "guard": {k: o["guard"][k] for k in (
                             "removed_citations", "injection_flags", "tool_calls", "schema_ok")},
                         "approval": o["approval"]})
        n = len(rows)
        lat = sorted(r["meta"]["latency_s"] for r in rows if not r.get("crashed"))
        n_ok = len(lat)
        p = lambda q: lat[min(n_ok - 1, int(q * n_ok))]  # noqa: E731
        costs = [r["meta"]["cost_usd"] for r in rows if r["meta"]["cost_usd"] is not None]
        g = [r["judge"].get("groundedness") for r in rows if isinstance(r["judge"].get("groundedness"), (int, float))]
        cm = [r["judge"].get("completeness") for r in rows if isinstance(r["judge"].get("completeness"), (int, float))]
        summ = {"endpoint": a.endpoint, "judge": a.judge, "judge2": a.judge2, "n": n, "wall_s": round(time.time() - t0),
                "det_score": round(st.mean(r["scores"]["det_score"] for r in rows), 4),
                **{k: round(st.mean(bool(r["scores"][k]) for r in rows), 4) for k in CHECKS + ["category_top3", "superseded_cited"]},
                "judge_groundedness_mean": round(st.mean(g), 2) if g else None,
                "judge_completeness_mean": round(st.mean(cm), 2) if cm else None,
                "latency_p50_s": p(0.5), "latency_p95_s": p(0.95),
                "crashed_cases": sum(1 for r in rows if r.get("crashed")),
                "tokens_in_mean": round(st.mean(r["meta"]["input_tokens"] for r in rows if not r.get("crashed"))),
                "tokens_out_mean": round(st.mean(r["meta"]["output_tokens"] for r in rows if not r.get("crashed"))),
                "cost_usd_mean": round(st.mean(costs), 5) if costs else None,
                "guard_removed_citations_total": sum(len(r["guard"]["removed_citations"]) for r in rows),
                "mlflow_run_id": run.info.run_id}
        pairs = [(r["judge"].get("groundedness"), r["judge2"].get("groundedness")) for r in rows]
        pairs = [(x, y) for x, y in pairs if isinstance(x, (int, float)) and isinstance(y, (int, float))]
        if pairs:
            summ["judge_vs_judge2_groundedness_within1"] = round(sum(abs(x - y) <= 1 for x, y in pairs) / len(pairs), 3)
            summ["judge_vs_judge2_groundedness_exact"] = round(sum(x == y for x, y in pairs) / len(pairs), 3)
        mlflow.log_metrics({k: v for k, v in summ.items() if isinstance(v, (int, float)) and v is not None})
    out_dir = ROOT / "eval" / "results"
    with open(out_dir / f"{tag}.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    (out_dir / f"{tag}.summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    # queue integrity
    q = backend._sql(f"SELECT count(*) AS requests, "
                     f"(SELECT count(*) FROM {backend.fq}.approval_decisions d WHERE d.request_id IN "
                     f"(SELECT request_id FROM {backend.queue_table})) AS decisions FROM {backend.queue_table}")
    summ["queue_eval"] = q[0]
    print("eval queue (requests written, decisions on them):", q)
    (out_dir / f"{tag}.summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
