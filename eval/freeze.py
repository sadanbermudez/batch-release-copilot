"""Hash the frozen eval files. `python eval/freeze.py` prints hashes; `--check` fails if they differ from FROZEN.md.

Eval v2 (2026-12-09): dev set, held-out set (and its source scenarios), red team, and the owner template.
The owner's own cases (eval/heldout/owner/scenarios.json) are frozen when they are added: run this script
and add the printed line to FROZEN.md in the same commit.
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "eval"
FILES = {"dev": E / "dev" / "cases.jsonl", "heldout": E / "heldout" / "cases.jsonl",
         "heldout_scenarios": E / "heldout" / "scenarios.json", "redteam": E / "redteam" / "redteam.jsonl",
         "owner_template": E / "heldout" / "owner" / "TEMPLATE.json", "gate": E / "gate.json"}
for extra in ("scenarios.json", "cases.jsonl"):
    if (E / "heldout" / "owner" / extra).exists():
        FILES["owner_" + extra.split(".")[0]] = E / "heldout" / "owner" / extra


def hashes():
    return {k: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for k, p in FILES.items()}


if __name__ == "__main__":
    h = hashes()
    if "--check" in sys.argv:
        txt = (E / "FROZEN.md").read_text(encoding="utf-8")
        bad = [k for k, v in h.items() if v not in txt]
        print("frozen files changed:", bad) if bad else print("frozen files match FROZEN.md")
        sys.exit(1 if bad else 0)
    for k, v in h.items():
        print(k, v)
