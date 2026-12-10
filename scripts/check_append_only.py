"""Fail if approval tables were ever rewritten. Usage: python scripts/check_append_only.py"""
import os
import sys
from pathlib import Path

os.environ.setdefault("BRC_PROFILE", "brc")
if os.environ.get("DATABRICKS_CLI_DIR"):  # optional: directory that holds the databricks CLI
    os.environ["PATH"] = os.environ["DATABRICKS_CLI_DIR"] + os.pathsep + os.environ["PATH"]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brc.agent.backends import DatabricksBackend  # noqa: E402
from brc.agent.tables import APPEND_ONLY, RETENTION, check_history  # noqa: E402

b = DatabricksBackend(profile="brc")
bad_any = False
for t in APPEND_ONLY:
    hist = b._sql(f"DESCRIBE HISTORY {b.fq}.{t}")
    ops = [r["operation"] for r in hist]
    bad = check_history([(r["operation"], r.get("operationParameters")) for r in hist])
    props = {r["key"]: r["value"] for r in b._sql(f"SHOW TBLPROPERTIES {b.fq}.{t}")}
    print(t, "appendOnly =", props.get("delta.appendOnly"), "ops =", sorted(set(ops)), "rewrites =", bad)
    ret = [props.get("delta.logRetentionDuration"), props.get("delta.deletedFileRetentionDuration")]
    print("   retention (log, files) =", ret)
    bad_any |= bool(bad) or props.get("delta.appendOnly") != "true" or any(r != RETENTION for r in ret)
sys.exit(1 if bad_any else 0)
