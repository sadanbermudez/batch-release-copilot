"""Hash the frozen eval files. `python eval/freeze.py` prints hashes; `--check` fails if they differ from FROZEN.md."""
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = {"cases": ROOT / "eval" / "cases" / "cases.jsonl", "redteam": ROOT / "eval" / "redteam" / "redteam.jsonl",
         "judge_prompt": ROOT / "eval" / "judge_prompt_v1.md"}


def hashes():
    return {k: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for k, p in FILES.items()}


if __name__ == "__main__":
    h = hashes()
    if "--check" in sys.argv:
        txt = (ROOT / "eval" / "FROZEN.md").read_text(encoding="utf-8")
        bad = [k for k, v in h.items() if v not in txt]
        print("frozen files changed:", bad) if bad else print("frozen files match FROZEN.md")
        sys.exit(1 if bad else 0)
    for k, v in h.items():
        print(k, v)
