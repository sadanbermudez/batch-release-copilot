"""Human approver CLI (runs in the approver's trust zone, not in the agent process).

  python -m brc_lab.approve <request_id> --approver <id> [--reject] [--state DIR]
  python -m brc_lab.approve --init-keys --key-file PRIV --pub-file PUB

Needs BRC_APPROVER_KEY_FILE (private key), BRC_APPROVER_PUBKEY_FILE and BRC_APPROVERS_FILE
(allow-list), or the matching --key-file/--pub-file/--approvers options.
"""
import argparse
import json
from pathlib import Path

from .approvals import ApprovalStore, ApproverConfig, generate_keypair


def main(argv=None):
    ap = argparse.ArgumentParser(description="Approve or reject a pending lab run request")
    ap.add_argument("request_id", nargs="?")
    ap.add_argument("--approver", help="your user id; must be on the approver allow-list")
    ap.add_argument("--reject", action="store_true")
    ap.add_argument("--reason", default="")
    ap.add_argument("--state", default="state")
    ap.add_argument("--key-file", help="approver private key (outside the agent's readable paths)")
    ap.add_argument("--pub-file")
    ap.add_argument("--approvers")
    ap.add_argument("--init-keys", action="store_true", help="generate an Ed25519 keypair and exit")
    a = ap.parse_args(argv)
    if a.init_keys:
        if not (a.key_file and a.pub_file):
            ap.error("--init-keys needs --key-file and --pub-file")
        generate_keypair(Path(a.key_file), Path(a.pub_file))
        print(f"private key {a.key_file} (keep it away from the agent), public key {a.pub_file}")
        return
    if not (a.request_id and a.approver):
        ap.error("request_id and --approver are required")
    cfg = ApproverConfig.from_env()
    if a.pub_file:
        cfg.public_key_file = Path(a.pub_file)
    if a.approvers:
        cfg.approvers_file = Path(a.approvers)
    store = ApprovalStore(Path(a.state), config=cfg, signing_key_file=Path(a.key_file) if a.key_file else None)
    r = store.load(a.request_id)
    print(json.dumps({k: r[k] for k in ("request_id", "plan_id", "plan_hash", "summary")}, indent=1))
    r = store.decide(a.request_id, a.approver, not a.reject, a.reason)
    print(f"{r['status']} by {r['approver_id']}")


if __name__ == "__main__":
    main()
