"""Move a registered agent from alias `challenger` to `champion` only if the eval gate passes; record every
decision (who, when, from, to, scores, gate result) in <catalog>.<schema>.release_decisions (append-only).

    python scripts/promote.py                       # gate + promote (alias only)
    python scripts/promote.py --deploy              # ... and point the serving endpoint at the new champion
    python scripts/promote.py --rollback --reason "..." [--to-version N] [--deploy]
    python scripts/promote.py --dry-run             # evaluate the gate, change and record nothing

Evidence: eval/results/current.json (written by eval/report.py) and eval/gate.json (floors). The challenger's
model-version tags (prompt_version, llm_endpoint, injection_classifier, set by databricks/06_register_agent.py)
must match the configuration the evidence was recorded with, otherwise the gate blocks: a score only counts
for the configuration that earned it.
"""
import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("DATABRICKS_CONFIG_PROFILE", os.environ.get("BRC_PROFILE", "brc"))

import mlflow  # noqa: E402
from databricks.sdk import WorkspaceClient  # noqa: E402

from brc.agent.release import check_gate  # noqa: E402

DDL = """CREATE TABLE IF NOT EXISTS {t} (
  decision_id STRING, model STRING, action STRING, from_version STRING, to_version STRING,
  decided_by STRING, decided_at TIMESTAMP, gate_passed BOOLEAN, gate_fails STRING, config_id STRING,
  evidence_json STRING, reason STRING)
TBLPROPERTIES (delta.appendOnly = true)"""


class Sql:
    def __init__(self, w, warehouse):
        self.w, self.wh = w, warehouse

    def __call__(self, stmt, params=None):
        from databricks.sdk.service.sql import StatementParameterListItem as P
        plist = [P(name=k, value=None if v is None else (str(v).lower() if isinstance(v, bool) else str(v)))
                 for k, v in (params or {}).items()]
        r = self.w.statement_execution.execute_statement(warehouse_id=self.wh, statement=stmt,
                                                         parameters=plist or None, wait_timeout="50s")
        t0 = time.time()
        while r.status.state.value in ("PENDING", "RUNNING"):
            if time.time() - t0 > 300:
                raise TimeoutError("SQL statement did not finish in 300 s")
            time.sleep(1.0)
            r = self.w.statement_execution.get_statement(r.statement_id)
        if r.status.state.value != "SUCCEEDED":
            raise RuntimeError(f"SQL failed: {r.status.error}")
        cols = [c.name for c in r.manifest.schema.columns] if r.manifest and r.manifest.schema else []
        return [dict(zip(cols, row, strict=True)) for row in (r.result.data_array or [])] if r.result else []


def alias_version(c, name, alias):
    try:
        return c.get_model_version_by_alias(name, alias)
    except Exception:  # noqa: BLE001 - alias not set
        return None


def deploy(w, endpoint_name, model, version, tags, catalog, schema, warehouse):
    from databricks.sdk.service.serving import ServedEntityInput
    # keep the endpoint's other settings (for example BRC_DEFER_QUEUE=1, re-audit N1); overlay what the version needs
    env = {}
    for s in (w.serving_endpoints.get(endpoint_name).config.served_entities or []):
        env.update(s.environment_vars or {})
    # a version without tags (registered before tagging) keeps the endpoint's current values; empty values never
    # overwrite (the rollback drill of 2026-12-09 found BRC_LLM_ENDPOINT dropped for an untagged version)
    want = {"BRC_LLM_ENDPOINT": tags.get("llm_endpoint"), "BRC_WAREHOUSE_ID": warehouse, "BRC_CATALOG": catalog,
            "BRC_SCHEMA": schema, "BRC_INJECTION_CLASSIFIER": tags.get("injection_classifier")}
    env.update({k: v for k, v in want.items() if v})
    env.setdefault("BRC_LLM_ENDPOINT", "databricks-qwen3-next-80b-a3b-instruct")
    env.setdefault("BRC_INJECTION_CLASSIFIER", "off")
    env.setdefault("BRC_DEFER_QUEUE", "1")
    ent = [ServedEntityInput(entity_name=model, entity_version=str(version), workload_size="Small",
                             scale_to_zero_enabled=True, environment_vars=env)]
    w.serving_endpoints.update_config(name=endpoint_name, served_entities=ent)
    t0 = time.time()
    while time.time() - t0 < 2400:
        e = w.serving_endpoints.get(endpoint_name)
        st = e.state
        if st.config_update.value != "IN_PROGRESS":
            served = [s.entity_version for s in (e.config.served_entities or [])]
            ok = st.config_update.value == "NOT_UPDATING" and str(version) in served
            return ok, f"config_update={st.config_update.value} ready={st.ready.value} served={served}"
        time.sleep(30)
    return False, "timeout waiting for the endpoint update"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", default=os.environ.get("BRC_CATALOG", "workspace"))
    ap.add_argument("--schema", default=os.environ.get("BRC_SCHEMA", "brc"))
    ap.add_argument("--model", default="deviation_agent")
    ap.add_argument("--endpoint-name", default="brc-deviation-agent")
    ap.add_argument("--evidence", default=str(ROOT / "eval" / "results" / "current.json"))
    ap.add_argument("--rollback", action="store_true")
    ap.add_argument("--to-version")
    ap.add_argument("--reason", default="")
    ap.add_argument("--deploy", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    w = WorkspaceClient(profile=os.environ.get("BRC_PROFILE")) if os.environ.get("BRC_PROFILE") else WorkspaceClient()
    wh = os.environ.get("BRC_WAREHOUSE_ID") or next(iter(w.warehouses.list())).id
    sql = Sql(w, wh)
    fq = f"{a.catalog}.{a.schema}"
    name = f"{fq}.{a.model}"
    table = f"{fq}.release_decisions"
    mlflow.set_registry_uri("databricks-uc")
    c = mlflow.MlflowClient()
    who = w.current_user.me().user_name
    champ = alias_version(c, name, "champion")
    prev = champ.version if champ else None

    if a.rollback:
        if not a.reason:
            sys.exit("--reason is required for a rollback")
        target = a.to_version or getattr(alias_version(c, name, "previous_champion"), "version", None)
        if not target:
            sys.exit("no previous_champion alias and no --to-version")
        action, to_v, passed, fails, evidence, cfg_id = "ROLLED_BACK", str(target), None, [], {}, None
    else:
        chal = alias_version(c, name, "challenger")
        if chal is None:
            sys.exit(f"{name} has no challenger alias")
        to_v = str(chal.version)
        cur = json.loads(Path(a.evidence).read_text(encoding="utf-8"))
        floors = json.loads((ROOT / "eval" / "gate.json").read_text(encoding="utf-8"))
        passed, fails = check_gate(cur, floors, for_promotion=True)
        tags = chal.tags or {}
        cfg = cur.get("config", {})
        for k_tag, k_cfg in (("prompt_version", "prompt_version"), ("llm_endpoint", "endpoint"),
                             ("injection_classifier", "injection_classifier"), ("system_prompt", "system_prompt"),
                             ("tools", "tools"), ("injection_prompt", "injection_prompt")):
            if tags.get(k_tag) != cfg.get(k_cfg):
                passed = False
                fails.append(f"challenger v{to_v} {k_tag}={tags.get(k_tag)!r} but evidence was recorded with {cfg.get(k_cfg)!r}")
        evidence = {s: {k: cur[s].get(k) for k in ("top1", "top1_ci95", "top3", "top3_ci95", "n", "strict_pass",
                                                   "approval_state_violations") if k in cur[s]}
                    for s in ("dev", "heldout", "redteam") if s in cur}
        cfg_id = cfg.get("id")
        action = "PROMOTED" if passed else "BLOCKED"
        if passed and prev == to_v:
            action = "NO_CHANGE"
    row = {"decision_id": str(uuid.uuid4()), "model": name, "action": action, "from_version": prev, "to_version": to_v,
           "decided_by": who, "gate_passed": passed, "gate_fails": json.dumps(fails), "config_id": cfg_id,
           "evidence_json": json.dumps(evidence), "reason": a.reason}
    print(json.dumps(row, indent=1))
    if a.dry_run:
        print("dry run: nothing changed, nothing recorded")
        return 0 if action != "BLOCKED" else 2
    if action in ("PROMOTED", "ROLLED_BACK"):
        if prev and prev != to_v:
            c.set_registered_model_alias(name, "previous_champion", prev)
        c.set_registered_model_alias(name, "champion", to_v)
        if a.deploy:
            tags = c.get_model_version(name, to_v).tags or {}
            ok, msg = deploy(w, a.endpoint_name, name, to_v, tags, a.catalog, a.schema, wh)
            row["reason"] = (row["reason"] + f" | endpoint {a.endpoint_name}: {msg}").strip(" |")
            print("endpoint:", msg)
            if not ok:
                row["action"] = action + "_DEPLOY_FAILED"
    sql(DDL.format(t=table))
    sql(f"INSERT INTO {table} VALUES (:decision_id, :model, :action, :from_version, :to_version, :decided_by, "  # noqa: S608 - table name from trusted args, values bound
        "current_timestamp(), CAST(:gate_passed AS BOOLEAN), :gate_fails, :config_id, :evidence_json, :reason)", row)
    print(f"recorded in {table}: {row['action']} {name} v{prev} -> v{to_v}")
    return 0 if row["action"] in ("PROMOTED", "ROLLED_BACK", "NO_CHANGE") else 2


if __name__ == "__main__":
    sys.exit(main())
