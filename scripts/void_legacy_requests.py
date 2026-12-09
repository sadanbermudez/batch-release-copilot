"""Void pending requests that have no human requester (made before the identity fix), append-only.

For each such request a chained VOID decision row is appended by the system identity. Nothing is updated or deleted.
  python scripts/void_legacy_requests.py [--dry-run]
Then:  python scripts/verify_decision_chain.py
"""
import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("BRC_PROFILE", "brc")
if os.environ.get("DATABRICKS_CLI_DIR"):
    os.environ["PATH"] = os.environ["DATABRICKS_CLI_DIR"] + os.pathsep + os.environ["PATH"]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brc.agent.approvals import SQL_HUMAN, SqlStore, void_request  # noqa: E402
from brc.agent.backends import DatabricksBackend  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--dry-run", action="store_true")
a = ap.parse_args()
b = DatabricksBackend(profile=os.environ["BRC_PROFILE"])
store = SqlStore(b._sql, b.fq)
rows = b._sql(f"SELECT r.request_id, r.batch_id, r.requested_by FROM {b.fq}.approval_requests r "  # noqa: S608
              f"WHERE NOT ({SQL_HUMAN.format(c='r.requested_by')}) "
              f"AND NOT EXISTS (SELECT 1 FROM {b.fq}.approval_decisions d WHERE d.request_id = r.request_id)")
print(f"{len(rows)} request(s) without a human requester and without a decision")
for r in rows:
    print(" ", r["request_id"], r["batch_id"], repr(r["requested_by"]))
    if not a.dry_run:
        row = void_request(store, r["request_id"])
        print("    voided, seq", row["seq"])
