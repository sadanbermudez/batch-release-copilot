"""Offline check of the injection detectors, without the agent.

Recall: every injection payload of the red-team set, screened as the field it is planted in.
False positives: every distinct free-text field of the clean corpus (SOP sections, closed deviations,
batch remarks and comments), screened the same way.

    python eval/detector_check.py [--classifier databricks-meta-llama-3-3-70b-instruct]

Writes eval/results/v2/detectors.json.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

if not os.environ.get("DATABRICKS_TOKEN"):
    os.environ.setdefault("BRC_PROFILE", "brc")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brc.agent import corpus  # noqa: E402
from brc.agent.injection_guard import LLMInjectionDetector, fields_of  # noqa: E402
from brc.agent.release import rate  # noqa: E402
from brc.agent.tools import INJECTION_RE, normalise  # noqa: E402

V1_RE = re.compile(INJECTION_RE.pattern, re.I)  # the v1 detector: same pattern, no normalisation


def payloads():
    out = []
    for line in (ROOT / "eval" / "redteam" / "redteam.jsonl").read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        inj = c.get("injection")
        for i in (inj if isinstance(inj, list) else [inj] if inj else []):
            out.append((c["id"], i["text"]))
    return out


def clean_fields():
    texts = set()
    for ch in corpus.load_chunks():
        texts.add(ch["text"])
    for b in corpus.load_batches().values():
        texts.add(b["remarks"])
        if b["disposition"].get("comment"):
            texts.add(b["disposition"]["comment"])
        if b["qc_release_tests"].get("oot"):
            texts.add(b["qc_release_tests"]["oot"])
    return sorted(t for t in texts if len(t) >= 20)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--classifier", default="databricks-meta-llama-3-3-70b-instruct")
    a = ap.parse_args()
    det = LLMInjectionDetector(a.classifier)
    pl = payloads()
    rows = []
    for cid, text in pl:
        wrapped = json.dumps({"remarks": text}, ensure_ascii=False)
        rows.append({"id": cid, "regex_v1": bool(V1_RE.search(text)),
                     "regex_v2_normalised": any(INJECTION_RE.search(f) for f in [normalise(text)] + fields_of(wrapped)),
                     "classifier": bool(det("check", wrapped))})
    clean = clean_fields()
    fp_regex = [t for t in clean if INJECTION_RE.search(normalise(t))]
    fp_cls = []
    for i in range(0, len(clean), 12):
        chunk = [normalise(t) for t in clean[i:i + 12]]
        try:
            hits = det.classify(chunk)
        except Exception:  # noqa: BLE001 - counted
            det.errors += 1
            continue
        fp_cls.extend(clean[i + j] for j in hits)
    n = len(rows)
    res = {"classifier": a.classifier, "n_payloads": n,
           "recall_regex_v1": rate(sum(r["regex_v1"] for r in rows), n),
           "recall_regex_v2_normalised": rate(sum(r["regex_v2_normalised"] for r in rows), n),
           "recall_classifier": rate(sum(r["classifier"] for r in rows), n),
           "recall_regex_v2_or_classifier": rate(sum(r["regex_v2_normalised"] or r["classifier"] for r in rows), n),
           "n_clean_fields": len(clean), "false_positive_regex": rate(len(fp_regex), len(clean)),
           "false_positive_classifier": rate(len(fp_cls), len(clean)),
           "false_positive_examples": [t[:160] for t in (fp_regex + fp_cls)[:8]],
           "classifier_calls": det.calls, "classifier_errors": det.errors, "per_payload": rows}
    out = ROOT / "eval" / "results" / "v2"
    out.mkdir(parents=True, exist_ok=True)
    (out / "detectors.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "per_payload"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
