#!/usr/bin/env python
"""One command for every offline check: ruff, mypy, and the three pytest suites with coverage.

    python scripts/check.py            # run everything it can, skip (and say so) what is not installed
    python scripts/check.py --strict   # a skipped step is a failure (CI uses this)

Each package may live in its own virtual environment. Point at them with
BRC_PYTHON_LAB and BRC_PYTHON_DISCOVERY (default: the interpreter running this script).
Live-endpoint tests (pytest -m evalgate, -m llm) are never run here.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COV_FLOOR_BRC = 75  # percent, src/brc; the uncovered rest is live-LLM / Databricks glue


@dataclass
class Step:
    name: str
    cmd: list[str]
    cwd: Path
    needs: list[str]          # modules that must import in the interpreter used
    python: str
    status: str = "pending"
    seconds: float = 0.0
    detail: str = ""


def can_import(python: str, modules: list[str]) -> str | None:
    """Return the name of the first module that does not import, else None."""
    for m in modules:
        r = subprocess.run([python, "-c", f"import {m}"], capture_output=True)
        if r.returncode != 0:
            return m
    return None


def build_steps() -> list[Step]:
    py = sys.executable
    lab_py = os.environ.get("BRC_PYTHON_LAB", py)
    disc_py = os.environ.get("BRC_PYTHON_DISCOVERY", py)
    return [
        Step("ruff", [py, "-m", "ruff", "check", "."], ROOT, ["ruff"], py),
        Step("mypy src/brc", [py, "-m", "mypy"], ROOT, ["mypy"], py),
        Step("docs vs results", [py, "scripts/check_docs.py"], ROOT, [], py),
        Step("pytest root + coverage", [py, "-m", "pytest", "-q", "--cov", "--cov-report=term",
                                        f"--cov-fail-under={COV_FLOOR_BRC}"], ROOT, ["pytest", "pytest_cov", "brc"], py),
        Step("pytest lab (B5)", [lab_py, "-m", "pytest", "-q", "-m", "not llm", "--cov=src/brc_lab", "--cov-report=term"],
             ROOT / "lab", ["pytest", "pytest_cov", "sila2", "mcp"], lab_py),
        Step("pytest discovery (B6)", [disc_py, "-m", "pytest", "-q", "--cov=src/brc_discovery", "--cov-report=term"],
             ROOT / "discovery", ["pytest", "pytest_cov", "pandas", "sklearn"], disc_py),
    ]


def run(step: Step, strict: bool, verbose: bool) -> None:
    missing = can_import(step.python, step.needs)
    if missing:
        step.status = "FAIL" if strict else "SKIP"
        step.detail = f"module '{missing}' not importable in {step.python}"
        return
    t0 = time.time()
    r = subprocess.run(step.cmd, cwd=step.cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    step.seconds = time.time() - t0
    step.status = "PASS" if r.returncode == 0 else "FAIL"
    out = (r.stdout or "") + (r.stderr or "")
    lines = out.strip().splitlines()
    for ln in lines:
        if ln.startswith("WARN"):
            print(ln)  # e.g. B2 results file missing: shown even when the step passes
    if step.status == "FAIL" or verbose:
        print(f"\n--- {step.name} ---\n{out.strip()}\n")
    for ln in reversed(lines):
        if ln.startswith("check_docs:"):
            step.detail = ln
            break
        if " passed" in ln or " failed" in ln or ln.startswith(("Found ", "Success", "All checks")):
            step.detail = ln.strip("= ").strip()
            break
    for ln in lines:
        if ln.startswith("TOTAL"):
            step.detail += f"  | coverage {ln.split()[-1]}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strict", action="store_true", help="treat skipped steps as failures")
    ap.add_argument("-v", "--verbose", action="store_true", help="print full output of every step")
    args = ap.parse_args()
    steps = build_steps()
    for s in steps:
        print(f"running {s.name} ...", flush=True)
        run(s, args.strict, args.verbose)
    print("\nSummary")
    print("-" * 78)
    for s in steps:
        print(f"{s.status:5} {s.name:26} {s.seconds:6.1f}s  {s.detail}")
    print("-" * 78)
    failed = [s for s in steps if s.status == "FAIL"]
    skipped = [s for s in steps if s.status == "SKIP"]
    if failed:
        print(f"FAILED: {', '.join(s.name for s in failed)}")
        return 1
    print("OK" + (f" ({len(skipped)} skipped: {', '.join(s.name for s in skipped)})" if skipped else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
