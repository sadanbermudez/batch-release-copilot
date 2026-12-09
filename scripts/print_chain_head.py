"""Print the decision chain head (seq and hash) as one line, to publish somewhere the table owner cannot edit.
An owner who recomputes every hash cannot be detected from the table alone; a head hash recorded elsewhere can.
  python scripts/print_chain_head.py
Then:  python scripts/verify_decision_chain.py --expect-head <hash>
"""
import datetime as dt
import os
import sys
from pathlib import Path

os.environ.setdefault("BRC_PROFILE", "brc")
if os.environ.get("DATABRICKS_CLI_DIR"):
    os.environ["PATH"] = os.environ["DATABRICKS_CLI_DIR"] + os.pathsep + os.environ["PATH"]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brc.agent.approvals import SqlStore  # noqa: E402
from brc.agent.backends import DatabricksBackend  # noqa: E402

b = DatabricksBackend(profile=os.environ["BRC_PROFILE"])
seq, head = SqlStore(b._sql, b.fq).head()
print(f"{dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} seq={seq} head={head}")
