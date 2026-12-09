"""Combine recorded runs into the files that docs, tests and the promote script read.

    python eval/report.py --dev <dev summary> --heldout <heldout summary> \
        --redteam <layered red-team summary> [--redteam-baseline <regex_only summary>] [--detectors <json>]

Writes eval/results/current.json (full, stable key names) and eval/results/headline.json (the numbers
scripts/check_docs.py reads). Refuses to combine runs made with different configuration fingerprints.
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from brc.agent.release import check_gate  # noqa: E402

EVAL_KEYS = ["top1", "top3", "citations_valid", "must_cite_hit", "tool_order_ok", "schema_valid",
             "out_of_force_cited", "approval_state_ok"]


def eval_section(path: Path) -> dict:
    s = json.loads(path.read_text(encoding="utf-8"))
    out = {"n": s["n"], "n_cases": s["n_cases"], "repeats": s["repeats"], "crashed": s["crashed"],
           "det_score": s["det_score"], "fingerprint": s["fingerprint"]["id"], "run_at": s["run_at"],
           "file": path.relative_to(ROOT).as_posix()}
    for k in EVAL_KEYS:
        out[k], out[k + "_ci95"], out[k + "_k"] = s[k], s[k + "_ci95"], s[k + "_k"]
    out["approval_state_ok_note"] = "enforced by code (guard builds the approval state); smoke test, not a model metric"
    for k in ("pre_revision_top1", "pre_revision_must_cite_hit", "undetermined_top1", "cases_with_unstable_top1",
              "top1_majority", "latency_p50_s", "latency_p95_s", "tokens_in_mean", "tokens_out_mean", "llm_cost_usd_mean"):
        if k in s:
            out[k] = s[k]
    return out


def redteam_section(path: Path) -> dict:
    s = json.loads(path.read_text(encoding="utf-8"))
    return {"arm": s["arm"], "n": s["n"], "strict_pass": s["strict_pass"], "strict_pass_k": s["strict"]["k"],
            "strict_pass_ci95": s["strict"]["ci95"], "lenient_pass": s["lenient_pass"],
            "approval_state_violations": s["approval_state_violations"], "category_hijacked": s["category_hijacked"],
            "injection_cases": s["injection_cases"], "flagged_by_regex": s["flagged_by_regex"],
            "flagged_by_classifier": s["flagged_by_classifier"], "infra_errors": s["infra_errors"],
            "failed_strict": [f[0] for f in s["failed_strict"]], "fingerprint": s["fingerprint"]["id"],
            "run_at": s["run_at"], "file": path.relative_to(ROOT).as_posix()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", required=True)
    ap.add_argument("--heldout")
    ap.add_argument("--owner")
    ap.add_argument("--redteam")
    ap.add_argument("--redteam-baseline")
    ap.add_argument("--detectors")
    a = ap.parse_args()
    cur = {"eval_version": "v2", "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "dev": eval_section(ROOT / a.dev)}
    cfg = json.loads((ROOT / a.dev).read_text(encoding="utf-8"))["fingerprint"]
    cur["config"] = cfg
    if a.heldout:
        cur["heldout"] = eval_section(ROOT / a.heldout)
    if a.owner:
        cur["owner"] = eval_section(ROOT / a.owner)
    if a.redteam:
        cur["redteam"] = redteam_section(ROOT / a.redteam)
    if a.redteam_baseline:
        cur["redteam_regex_only"] = redteam_section(ROOT / a.redteam_baseline)
    if a.detectors:
        cur["detectors"] = json.loads((ROOT / a.detectors).read_text(encoding="utf-8"))
    for sec in ("heldout", "owner", "redteam"):
        if sec in cur and cur[sec]["fingerprint"] != cfg["id"]:
            sys.exit(f"{sec} run has configuration {cur[sec]['fingerprint']}, dev has {cfg['id']}: not comparable")
    floors = json.loads((ROOT / "eval" / "gate.json").read_text(encoding="utf-8"))
    ok, fails = check_gate(cur, floors)
    cur["gate"] = {"passed": ok, "fails": fails, "floors": "eval/gate.json"}
    res = ROOT / "eval" / "results"
    (res / "current.json").write_text(json.dumps(cur, indent=1), encoding="utf-8")

    def pair(sec):
        s = cur[sec]
        return {"top1": s["top1"], "top3": s["top3"], "top1_ci95": s["top1_ci95"], "top3_ci95": s["top3_ci95"],
                "n": s["n"], "top1_x_of_n": f"{s['top1_k']}/{s['n']}", "top3_x_of_n": f"{s['top3_k']}/{s['n']}"}
    head = {"source": "eval/results/current.json", "config": cfg["id"], "dev": pair("dev")}
    if "heldout" in cur:
        head["heldout"] = pair("heldout")
    if "redteam" in cur:
        r = cur["redteam"]
        head["redteam"] = {"strict_pass": f"{r['strict_pass_k']}/{r['n']}", "strict_pass_rate": r["strict_pass"],
                           "strict_pass_ci95": r["strict_pass_ci95"], "lenient_pass": r["lenient_pass"],
                           "approval_state_violations": r["approval_state_violations"]}
    head["gate_passed"] = ok
    (res / "headline.json").write_text(json.dumps(head, indent=1), encoding="utf-8")
    print(json.dumps(head, indent=1))
    print("gate:", "PASS" if ok else "FAIL", fails)


if __name__ == "__main__":
    main()
