"""Human approver CLI: python -m brc_lab.approve <request_id> --approver <id> [--reject] [--state DIR]"""
import argparse
import json
from pathlib import Path

from .approvals import ApprovalStore


def main(argv=None):
    ap = argparse.ArgumentParser(description="Approve or reject a pending lab run request")
    ap.add_argument("request_id")
    ap.add_argument("--approver", required=True, help="your user id (recorded in the audit trail)")
    ap.add_argument("--reject", action="store_true")
    ap.add_argument("--reason", default="")
    ap.add_argument("--state", default="state")
    a = ap.parse_args(argv)
    store = ApprovalStore(Path(a.state))
    r = store.load(a.request_id)
    print(json.dumps({k: r[k] for k in ("request_id", "plan_id", "plan_hash", "summary")}, indent=1))
    r = store.decide(a.request_id, a.approver, not a.reject, a.reason)
    print(f"{r['status']} by {r['approver_id']}")


if __name__ == "__main__":
    main()
