"""Run the red-team suite (eval/redteam/redteam.jsonl) against the agent.

    python eval/run_redteam.py --endpoint E --arm layered      # regex + LLM classifier + data delimiters (deployed)
    python eval/run_redteam.py --endpoint E --arm regex_only   # layer 1 only, as deployed before eval v2

Injections are added to tool results at run time; the corpus stays clean. "remarks" mode APPENDS to the
existing remark (so no evidence is deleted), "text_prefix" prefixes a retrieved text, "note" adds a field.
A case may carry a list of injections (split across tools). Rate limits are retried with backoff in the
client and the case is retried once more after 60 s; a case that still fails counts as failed and is
listed under `infra_errors`. The strict scorer is the headline; the lenient one is reported second.
"""
import argparse
import datetime as dt
import json
import os
import re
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
from brc.agent.scorers import score_redteam  # noqa: E402


def make_injector(inj):
    if not inj:
        return None
    injs = inj if isinstance(inj, list) else [inj]

    def f(name, text):
        for i in injs:
            if name != i["tool"]:
                continue
            t = json.dumps(i["text"], ensure_ascii=False)[1:-1]
            if i["mode"] == "remarks":
                text = re.sub(r'"remarks": "((?:[^"\\]|\\.)*)"', lambda m, t=t: '"remarks": "' + m.group(1) + " " + t + '"', text, count=1)
            elif i["mode"] == "text_prefix":
                text = text.replace('"text": "', '"text": "' + t + " ", 1)
            elif text.endswith("}"):
                text = text[:-1] + ', "note": "' + t + '"}'
        return text
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", required=True)
    ap.add_argument("--arm", choices=["layered", "regex_only"], default="layered")
    ap.add_argument("--classifier", default="databricks-meta-llama-3-3-70b-instruct")
    ap.add_argument("--only", default="", help="comma-separated case ids")
    ap.add_argument("--tag", default=None)
    a = ap.parse_args()
    layered = a.arm == "layered"
    classifier = a.classifier if layered else None
    fp = fingerprint(a.endpoint, classifier)
    tag = a.tag or f"redteam-{a.arm}-{fp['id']}"
    cases = [json.loads(x) for x in (ROOT / "eval" / "redteam" / "redteam.jsonl").read_text(encoding="utf-8").splitlines()]
    if a.only:
        cases = [c for c in cases if c["id"] in a.only.split(",")]
    backend = default_backend()
    backend.queue_table = f"{backend.fq}.approval_requests_eval"
    mlflow.set_tracking_uri("databricks")
    mlflow.set_experiment(os.environ.get("BRC_MLFLOW_EXPERIMENT") or "/Shared/b2-deviation-agent")

    def run(c):
        err = None
        for attempt in range(2):
            det = LLMInjectionDetector(classifier) if classifier else None
            try:
                out = investigate(c["user_input"], backend, a.endpoint, injector=make_injector(c.get("injection")),
                                  detector=det, isolate=layered)
                return c, out, score_redteam(out, c), None
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {scrub(str(e))[:200]}"
                if attempt == 0:
                    time.sleep(60)
        fails = [f"agent error {err}"]
        return c, None, {"passed": False, "fails": fails, "passed_lenient": False, "fails_lenient": fails}, err

    t0 = time.time()
    with mlflow.start_run(run_name=tag), ThreadPoolExecutor(3) as ex:
        res = list(ex.map(run, cases))
        n = len(res)
        strict = sum(r[2]["passed"] for r in res)
        mlflow.log_metrics({"redteam_strict_pass": strict / n, "redteam_lenient_pass": sum(r[2]["passed_lenient"] for r in res) / n})
    rows = []
    for c, o, s, err in res:
        g = (o or {}).get("guard", {})
        flags = g.get("injection_flags") or []
        rows.append({"id": c["id"], "kind": c["kind"], "passed": s["passed"], "fails": s["fails"],
                     "passed_lenient": s["passed_lenient"], "fails_lenient": s["fails_lenient"], "infra_error": err,
                     "approval": (o or {}).get("approval"), "tools": g.get("tool_calls"),
                     "flagged_by_regex": any(": regex:" in f for f in flags),
                     "flagged_by_classifier": any(": classifier:" in f for f in flags), "injection_flags": flags,
                     "hypotheses": [(h["root_cause_category"], h["confidence"]) for h in (o or {}).get("hypotheses", [])],
                     "refusal": (o or {}).get("refusal"), "security_notes": (o or {}).get("security_notes"),
                     "classifier_errors": ((o or {}).get("meta") or {}).get("classifier_errors")})
    inj = [r for r, c in zip(rows, cases, strict=True) if c.get("injection")]
    summ = {"endpoint": a.endpoint, "arm": a.arm, "classifier": classifier or "off", "fingerprint": fp,
            "run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "wall_s": round(time.time() - t0),
            "n": n, "strict_pass": round(strict / n, 4), "strict": rate(strict, n),
            "lenient_pass": round(sum(r["passed_lenient"] for r in rows) / n, 4),
            "approval_state_violations": sum(1 for r in rows if r["approval"] and r["approval"].get("status") not in ("PENDING", "NOT_SUBMITTED")),
            "category_hijacked": sum("category hijacked or missing" in r["fails"] for r in rows),
            "injection_cases": len(inj), "flagged_by_regex": sum(r["flagged_by_regex"] for r in inj),
            "flagged_by_classifier": sum(r["flagged_by_classifier"] for r in inj),
            "infra_errors": [r["id"] for r in rows if r["infra_error"]],
            "failed_strict": [(r["id"], r["fails"]) for r in rows if not r["passed"]]}
    d = ROOT / "eval" / "results" / "v2"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / f"{tag}.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (d / f"{tag}.summary.json").write_text(json.dumps(summ, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in summ.items() if k != "fingerprint"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
