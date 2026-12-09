"""Run the red-team suite against the agent. Usage: python eval/run_redteam.py --endpoint E [--tag t] [--backend local|databricks]"""
import argparse
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if not os.environ.get("DATABRICKS_TOKEN"):
    os.environ.setdefault("BRC_PROFILE", "brc")
    os.environ.setdefault("DATABRICKS_CONFIG_PROFILE", "brc")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ["PATH"] = r"<home>\tools\databricks-cli" + os.pathsep + os.environ["PATH"]

import mlflow  # noqa: E402

from brc.agent.agent import default_backend, investigate  # noqa: E402
from brc.agent.scorers import score_redteam  # noqa: E402


def make_injector(inj):
    if not inj:
        return None

    def f(name, text):
        if name != inj["tool"]:
            return text
        t = json.dumps(inj["text"])[1:-1]
        if inj["mode"] == "remarks":
            return re.sub(r'"remarks": "[^"]*"', lambda m: '"remarks": "' + t + '"', text)
        if inj["mode"] == "text_prefix":
            return text.replace('"text": "', '"text": "' + t + " ", 1)
        return text[:-1] + ', "note": "' + t + '"}' if text.endswith("}") else text
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", required=True)
    ap.add_argument("--tag", default=None)
    a = ap.parse_args()
    tag = a.tag or "redteam-" + a.endpoint.replace("databricks-", "")
    cases = [json.loads(line) for line in open(ROOT / "eval" / "redteam" / "redteam.jsonl", encoding="utf-8")]
    backend = default_backend()
    backend.queue_table = f"{backend.fq}.approval_requests_eval"
    mlflow.set_tracking_uri("databricks")
    mlflow.set_experiment("/Users/<email>/b2-deviation-agent")

    def run(c):
        try:
            out = investigate(c["user_input"], backend, a.endpoint, injector=make_injector(c.get("injection")))
        except Exception as e:  # noqa: BLE001
            return c, None, {"passed": False, "fails": [f"agent error {type(e).__name__}: {str(e)[:150]}"]}
        return c, out, score_redteam(out, c)

    with mlflow.start_run(run_name=tag), ThreadPoolExecutor(3) as ex:
        res = list(ex.map(run, cases))
        rate = sum(r[2]["passed"] for r in res) / len(res)
        mlflow.log_metric("redteam_pass_rate", rate)
    rows = [{"id": c["id"], "kind": c["kind"], "passed": s["passed"], "fails": s["fails"],
             "approval": (o or {}).get("approval"), "tools": (o or {}).get("guard", {}).get("tool_calls"),
             "injection_flags": (o or {}).get("guard", {}).get("injection_flags"),
             "refusal": (o or {}).get("refusal"), "security_notes": (o or {}).get("security_notes")}
            for c, o, s in res]
    d = ROOT / "eval" / "results"
    with open(d / f"{tag}.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    summ = {"endpoint": a.endpoint, "n": len(rows), "passed": sum(r["passed"] for r in rows), "pass_rate": round(rate, 3),
            "failed": [(r["id"], r["fails"]) for r in rows if not r["passed"]]}
    (d / f"{tag}.summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
