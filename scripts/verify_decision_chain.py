"""Verify the approval_decisions hash chain. Exit 1 if it is broken. Run it on a schedule and keep the head hash
somewhere the table owner cannot edit (a ticket, a signed e-mail, the QMS): a deleted tail is only detectable that way.

  python scripts/verify_decision_chain.py [--print-head] [--expect-head <hash>]
"""
import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("BRC_PROFILE", "brc")
if os.environ.get("DATABRICKS_CLI_DIR"):
    os.environ["PATH"] = os.environ["DATABRICKS_CLI_DIR"] + os.pathsep + os.environ["PATH"]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brc.agent.approvals import SqlStore, verify_chain  # noqa: E402
from brc.agent.backends import DatabricksBackend  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--print-head", action="store_true")
ap.add_argument("--expect-head")
a = ap.parse_args()
b = DatabricksBackend(profile=os.environ["BRC_PROFILE"])
rows = SqlStore(b._sql, b.fq).chain_rows()
problems = verify_chain(rows)
legacy = b._sql(f"SELECT count(*) AS n FROM {b.fq}.approval_decisions WHERE seq IS NULL")[0]["n"]  # noqa: S608
chained = [r for r in rows if r.get("seq") is not None]
head = chained[-1]["row_hash"] if chained else "GENESIS"
print(f"decision rows: {len(rows)}  rows without seq: {legacy} (any not in KNOWN_UNCHAINED is a PROBLEM below)  head: {head}")
for p in problems:
    print("PROBLEM", p)
if a.expect_head and a.expect_head != head:
    problems.append("head hash differs from the recorded one (tail removed or rows added)")
    print("PROBLEM head differs from --expect-head")
sys.exit(1 if problems else 0)
