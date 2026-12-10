# 02. Environments, promotion and change control

Status: target design. The prototype runs in one Databricks Free Edition workspace with one `dev` bundle target and one user. Everything below that goes beyond that is a design, marked as such.

## Today vs target
| Topic | Prototype (as built) | Target (wave 1) |
| --- | --- | --- |
| Workspaces | 1 (Free Edition) | 3: dev, test, prod, in the client's Azure tenant, private networking |
| Catalogs | `workspace.brc` | `brc_dev`, `brc_test`, `brc_prod`, each bound to its workspace |
| Bundle targets | `dev` only (`databricks.yml`) | `dev`, `test`, `prod` |
| Identity | one user, OAuth browser login | Entra ID groups and one service principal per environment and role |
| CI | `.github/workflows/ci.yml`: ruff and pytest. Never run on a hosted runner (nothing pushed) | Pipeline below |
| Promotion | training job sets alias `champion` directly (`databricks/02_train_register.py`) | challenger first, gate, then champion by a release pipeline |
| Eval gate | Floors in `eval/gate.json`, written before the first eval-v2 run and frozen by hash (`eval/FROZEN.md`); `tests/test_eval_gate.py` fails if the recorded result was made with a different prompt, tool schema, endpoint or corpus; `scripts/promote.py` promotes only with dev, held-out and red-team runs all above their floors (it blocked the sys-v8 candidate). The old `eval/baseline.json` is gone | run the eval and `promote.py` as a pipeline task instead of by hand |

## Workspaces and catalogs
- One Unity Catalog metastore per region. Three workspaces attached to it.
- Workspace-catalog binding: `brc_prod` is bound only to the prod workspace. Dev users cannot read prod data from the dev workspace even with a grant.
- Schemas per catalog: `raw` (volume), `bronze`, `silver`, `gold`, `kb` (corpus and index source), `gxp` (approval queue and audit), `ml` (models), `monitoring` (inference tables, monitor outputs, eval results). The prototype keeps everything in one schema `brc`. Splitting by purpose makes grants simpler and matches the Snowflake layout B3a used (RAW, CURATED, ML).
- Test data: `brc_test` holds a frozen copy of the evaluation data and masked samples of production data, never live GxP records.
- A separate `research` catalog for B6. It is out of GMP scope and should not share grants with GMP data.

## Bundle targets
```yaml
# Target design. Only `dev` exists in databricks.yml today.
targets:
  dev:
    mode: development
    default: true
    variables: { catalog: brc_dev }
  test:
    mode: production
    workspace: { host: https://<test-workspace> }
    run_as: { service_principal_name: sp-brc-deploy-test }
    variables: { catalog: brc_test }
  prod:
    mode: production
    workspace: { host: https://<prod-workspace> }
    run_as: { service_principal_name: sp-brc-deploy-prod }
    variables: { catalog: brc_prod }
    permissions:
      - group_name: brc-run-team
        level: CAN_VIEW
```
Rules:
- Humans deploy only to `dev`. `test` and `prod` are deployed only by the pipeline identity.
- Wheels go to a versioned path (`/Volumes/<catalog>/raw/wheels/brc-<version>.whl`). The prototype pins a wheel per job (`brc-0.1.0` for B1, `brc-0.2.0` for B2). The target pins the same version across all jobs of a release.
- Serving endpoints and the App are declared in the bundle too (today the endpoint and App were created by script).

## CI/CD pipeline and gates

```mermaid
flowchart LR
    pr["Pull request"] --> g1["G1 Static<br/>ruff, unit tests,<br/>freeze check"]
    g1 --> g2["G2 Security<br/>dependency audit,<br/>secret scan, SAST"]
    g2 --> g3["G3 Build<br/>wheel, bundle validate"]
    g3 --> m["Merge to main"]
    m --> d["Deploy to test<br/>(pipeline identity)"]
    d --> g4["G4 Model gates<br/>B1 accuracy, drift tests"]
    g4 --> g5["G5 Eval gate<br/>frozen eval vs baseline"]
    g5 --> g6["G6 Red-team gate<br/>17 of 17"]
    g6 --> g7["G7 Human approval<br/>QA + system owner"]
    g7 --> p["Deploy to prod,<br/>set champion alias"]
```

| Gate | What runs | Pass rule | Exists today |
| --- | --- | --- | --- |
| G1 Static | `ruff check .`, `pytest` (unit), `python eval/freeze.py --check` | all green | yes (ruff, pytest, freeze test in `tests/test_eval_gate.py`) |
| G2 Security | `pip-audit` on the locked requirements, a secret scanner (e.g. gitleaks), `bandit` on `src/`, licence check of data sources | no high or critical finding unwaived | no. Proposed |
| G3 Build | build wheel, `databricks bundle validate -t test` | valid | partly (wheel built by hand) |
| G4 Model gates | `tests/test_model_gate.py`, `tests/test_drift.py` against test-workspace data | thresholds in 01 (SS-4 to SS-6) | yes, local. Needs data in CI |
| G5 Eval gate | `pytest -m evalgate`: re-runs the frozen eval on the candidate | deterministic score not below baseline minus tolerance; approval rule 100%; superseded citations 0 | code yes, baseline not recorded |
| G6 Red-team gate | `eval/run_redteam.py` | all 17 cases pass | code yes, results in `eval/results/` |
| G7 Human approval | change record reviewed by system owner and QA. Evidence pack attached: gate outputs, MLflow run ids, eval summary, diff of prompts and config | signed | no. Process design |

Why live LLM gates run after merge, in test: they cost tokens and take 10 to 25 minutes (`docs/runbook-b2.md`). Pull requests run the cheap, deterministic gates. The live gates run once per release candidate.

What triggers the full agent re-evaluation: any change to the system prompt (`PROMPT_VERSION` in `src/brc/agent/agent.py`), tool specs (`TOOL_SPECS` in `tools.py`), the guard, the LLM endpoint, the retrieval filters or the corpus build. A change of the provider's model behind the same endpoint name also counts. Pin model versions where the provider allows it.

## Model alias promotion
Unity Catalog aliases are mutable pointers to model versions. The design uses two.

| Alias | Meaning | Set by |
| --- | --- | --- |
| `challenger` | candidate that passed G1 to G4 in test | training or registration job in test |
| `champion` | version in use in prod | release pipeline after G7 |

Flow:
1. The test job trains or logs the candidate into `brc_test.ml.<model>` and sets `challenger`.
2. G4 to G6 run against `challenger`.
3. After G7, the release pipeline copies the exact version into `brc_prod.ml.<model>` (MLflow `copy_model_version`, so the artifact is identical, not retrained) and sets `champion` there.
4. Batch jobs and serving endpoints resolve `@champion` at start-up. Scoring output records the version (`gold_predictions` and Snowflake `CURATED.PREDICTIONS` both store model name and version).

Change from the prototype: `databricks/02_train_register.py` and `scripts/log_register_agent.py` set `champion` directly. That is acceptable in dev. In test and prod it must not happen.

Shadow mode for the agent: before a new agent version becomes champion, run it as `challenger` on the same requests in prod for one to two weeks, writing to `approval_requests_eval` (already separated in the prototype) and never to the real request table. Compare citation validity, category agreement with the champion and cost.

## Rollback
- **Model or agent:** point `champion` back to the previous version (`docs/runbook-b2.md`, Roll back). Serving endpoints that pin a version are updated to the same version. Target time: 15 minutes. No retraining, no rebuild.
- **Code:** redeploy the previous bundle tag with its pinned wheel.
- **Data:** Delta time travel for derived tables (`RESTORE TABLE ... TO VERSION AS OF`). GxP tables are never restored over. A wrong decision is corrected by a new audited record, not by rewriting history.
- **Retrieval index:** rebuild from `kb_chunks` at the previous Delta version.
- Every rollback is a change record with a reason.

## Change control fit for GxP
| Change class | Examples | Path | Re-validation |
| --- | --- | --- | --- |
| Minor, no GxP impact | docs, UI text, dashboard layout | PR + G1 to G3 | none; recorded in release notes |
| Standard | new model version inside the validated method and range, corpus refresh, dependency patch | full pipeline G1 to G7 | gate evidence is the test record (CSA-style, automated tests count when the process is controlled) |
| Major | new instrument, new product, new range, new LLM family, new tool for the agent, change to the approval flow | change request to the change board before work starts; updated risk assessment | targeted re-validation per the validation plan (`docs/consulting/07-validation-approach.md`) |
| Emergency | unsafe output in prod | rollback first, then a retrospective change record within 2 working days | assess impact on records decided since the faulty version |

Controls that make this auditable:
- The configuration baseline of a release is the git tag plus `databricks.yml`, the wheel version, the model versions behind each alias and the frozen eval hashes.
- MLflow runs carry the git commit, the prompt version and the LLM endpoint (`scripts/log_register_agent.py` logs `llm_endpoint` and `prompt_version`; the git commit is to add).
- Eval sets are never edited after the first scored run. A change makes a new eval version (`eval/FROZEN.md`).
- Separation of duties: the person who writes a change cannot approve its release. The pipeline identity, not a person, sets prod aliases.

## Known gaps
1. Only `dev` exists. Nothing in this document beyond that has run.
2. G2 security scans do not exist yet.
3. The eval baseline is not recorded, so G5 skips.
4. B1 training sets `champion` directly.
5. CI has never run on a hosted runner; data-dependent tests skip without the data.
