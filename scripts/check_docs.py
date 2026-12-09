#!/usr/bin/env python
"""Keep numbers in the docs tied to the results files.

A number in a doc that comes from a results file is written as a marker:

    <!--n:b1:assay.metrics.test_1.rmsep:.2f-->4.29<!--/n-->

    n:<source>:<path>:<format>

Sources
    b1  docs/results/b1_local_results.json
    b2  eval/results/headline.json (override with the BRC_B2_RESULTS environment variable)

Expected keys in the B2 file (written by the eval, not by hand):
    dev.top1, dev.top3          root-cause top-1 and top-3 on the 30 development cases (fractions 0..1)
    heldout.top1, heldout.top3  the same on the held-out set
    redteam.strict_pass         red-team cases passed under the strict scorer (a fraction, or a string such as "15/17")

Formats: ".2f" and similar (Python format spec), "pct0" / "pct1" (a fraction shown as a percent), "str".

    python scripts/check_docs.py          check: every marker equals the results value; warn when B2 results are missing
    python scripts/check_docs.py --fill   rewrite the text between markers from the results files
    python scripts/check_docs.py --strict a missing results file is an error

It also fails on phrases that are known to be stale (see STALE).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "b1": lambda: ROOT / "docs" / "results" / "b1_local_results.json",
    "b2": lambda: Path(os.environ.get("BRC_B2_RESULTS", ROOT / "eval" / "results" / "headline.json")),
}
MARK = re.compile(r"<!--n:(?P<src>\w+):(?P<path>[\w.\-]+):(?P<fmt>[\w.]+)-->(?P<val>.*?)<!--/n-->", re.S)
MARK_B2_SHORT = re.compile(r"<!--n:(?P<path>b2\.[\w.\-]+)-->(?P<val>.*?)<!--/n-->", re.S)  # b2.dev.top1 style

# (pattern, files where it is allowed, why it is stale)
STALE = [
    (r"B3:? *not started", ("docs/audits/",), "B3 is built"),
    (r"\bapproval_audit\b", ("docs/adr/0004-human-approval-gate.md", "docs/adr/0009-append-only-approval-tables.md",
                             "docs/audits/", "docs/security/"), "table no longer exists (ADR 0009)"),
    (r"\bdecided_by\b", ("docs/adr/", "docs/audits/", "docs/security/"), "column no longer exists (ADR 0009)"),
    (r"results pending", ("docs/audits/",), "results exist"),
    (r"branch `b\d", ("docs/audits/",), "branches are merged"),
]
DOC_GLOBS = ("README.md", "docs/**/*.md")


def lookup(data, path: str):
    cur = data
    for part in path.split("."):
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    return cur


def fmt(value, f: str) -> str:
    if f == "str":
        return str(value)
    if f.startswith("pct"):
        if isinstance(value, str):
            return value
        return f"{100 * float(value):.{int(f[3:] or 0)}f}%"
    return format(value, f)


def load(src: str):
    p = SOURCES[src]()
    if not p.exists():
        return None, p
    return json.loads(p.read_text(encoding="utf-8")), p


def docs():
    seen = set()
    for g in DOC_GLOBS:
        for p in sorted(ROOT.glob(g)):
            if p not in seen:
                seen.add(p)
                yield p


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fill", action="store_true")
    ap.add_argument("--strict", action="store_true", help="missing results file is an error, not a warning")
    args = ap.parse_args()

    cache: dict = {}
    errors: list[str] = []
    warnings: list[str] = []
    n_ok = 0

    def get(src):
        if src not in cache:
            cache[src] = load(src)
        return cache[src]

    for doc in docs():
        text = doc.read_text(encoding="utf-8")
        rel = doc.relative_to(ROOT).as_posix()

        def repl(m: re.Match, rel=rel) -> str:
            nonlocal n_ok
            if "src" in m.groupdict() and m.groupdict().get("src"):
                src, path, f = m["src"], m["path"], m["fmt"]
            else:  # short b2 form: default percent for top1/top3, string otherwise
                src, path = "b2", m["path"][3:]
                f = "pct0"  # fractions as whole percents; strings pass through
            data, p = get(src)
            if data is None:
                msg = f"{rel}: results file missing for '{src}:{path}' ({p})"
                (errors if args.strict else warnings).append(msg)
                return m.group(0)
            try:
                want = fmt(lookup(data, path), f)
            except (KeyError, IndexError, ValueError, TypeError) as e:
                errors.append(f"{rel}: key {src}:{path} not usable ({e!r}) in {p.name}")
                return m.group(0)
            if args.fill:
                return m.group(0).replace(m["val"], want) if m["val"] != want else m.group(0)
            if m["val"].strip() != want:
                errors.append(f"{rel}: {src}:{path} is '{m['val']}' in the doc but '{want}' in {p.name}")
            else:
                n_ok += 1
            return m.group(0)

        new = MARK.sub(repl, text)
        new = MARK_B2_SHORT.sub(repl, new)
        if args.fill and new != text:
            doc.write_text(new, encoding="utf-8")
            print(f"filled {rel}")

        for pat, allowed, why in STALE:
            if any(rel.startswith(a) for a in allowed):
                continue
            for m in re.finditer(pat, text):
                line = text.count("\n", 0, m.start()) + 1
                errors.append(f"{rel}:{line}: stale text '{m.group(0)}' ({why})")

    # B2 placeholders left unfilled when the results exist
    for w in warnings:
        print("WARN", w)
    for e in errors:
        print("FAIL", e)
    print(f"check_docs: {n_ok} numbers match, {len(warnings)} warnings, {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
