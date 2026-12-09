"""Create or migrate the approval tables, set retention, seed approvers, and (optionally) apply least-privilege grants.

  python scripts/setup_approvals.py                         # tables + properties + placeholder approvers
  python scripts/setup_approvals.py --approver a@b.org ...  # add real approvers (kept out of code on purpose)
  python scripts/setup_approvals.py --revoke a@b.org        # end an approver's validity now
  python scripts/setup_approvals.py --grants --app-principal <app SP client id> --agent-principal <name>

Free Edition has one human user and no way to create the second identity the split needs; see docs/security/fixes.md.
"""
import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("BRC_PROFILE", "brc")
if os.environ.get("DATABRICKS_CLI_DIR"):
    os.environ["PATH"] = os.environ["DATABRICKS_CLI_DIR"] + os.pathsep + os.environ["PATH"]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brc.agent import setup_approvals as sa  # noqa: E402
from brc.agent.backends import DatabricksBackend  # noqa: E402
from brc.agent.tables import APPEND_ONLY, CONTRACTS  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--approver", action="append", default=[])
ap.add_argument("--revoke", action="append", default=[])
ap.add_argument("--grants", action="store_true")
ap.add_argument("--app-principal")
ap.add_argument("--agent-principal")
a = ap.parse_args()
b = DatabricksBackend(profile=os.environ["BRC_PROFILE"])
for t in [*APPEND_ONLY, "approvers"]:
    if t in CONTRACTS:
        print(t, "->", sa.ensure_table(b._sql, b.fq, t))
print("seeded:", sa.seed_approvers(b._sql, b.fq, a.approver or None, "scripts/setup_approvals.py"))
for e in a.revoke:
    sa.revoke_approver(b._sql, b.fq, e)
    print("revoked", e)
if a.grants:
    if not (a.app_principal and a.agent_principal):
        sys.exit("--grants needs --app-principal and --agent-principal")
    for s in sa.grant_statements(b.fq, a.app_principal, a.agent_principal):
        try:
            b._sql(s)
            print("ok  ", s)
        except RuntimeError as e:
            print("FAIL", s, "->", str(e)[:160])
