# Batch Release Copilot

An AI system for pharmaceutical manufacturing quality, built and run the way a client engagement is delivered.

- **B1 Tablet quality soft sensor**: near-infrared spectra to assay, hardness and weight (IDRC 2002 Shootout data, 655 tablets, two spectrometers, 600-1898 nm). Databricks, MLflow, Unity Catalog. The second spectrometer is used to stage a real instrument-change drift event.
- **B2 Deviation investigation agent**: retrieval over SOPs and batch records (synthetic, clearly labelled), cited root-cause ranking, human sign-off before any record changes.
- **B3 Snowflake rebuild** and a measured platform comparison.

## Status
- B1: done. Model, drift monitor, calibration transfer, tests, Databricks bundle (tables, training, UC model, batch scoring, serving endpoint). See [docs/b1-soft-sensor.md](docs/b1-soft-sensor.md).
- B2: built, evaluated and registered. A tool-calling deviation agent over synthetic SOPs, batch records and past deviations. Frozen 30-case eval, 17-case red team, append-only human approval gate, Databricks App. See [docs/b2-deviation-agent.md](docs/b2-deviation-agent.md), the ADRs in [docs/adr](docs/adr) and the [runbook](docs/runbook-b2.md).
- B3: not started.

B2 numbers (Qwen3-Next-80B, 30 frozen cases): deterministic score 0.90, top-1 root cause 80%, top-3 90%, valid schema 100%, red team 15 of 17 passed in the last run with no approval-state or forbidden-tool failure, about 0.008 USD and 38 s per investigation. The cases are synthetic and come from the same templates as the corpus.

## Run it

### Prerequisites
- Python 3.11 and git. Everything below runs on Windows, macOS or Linux (Windows: use Git Bash for the `.sh` files, and `.venv/Scripts/python` instead of `.venv/bin/python`).
- B1 and B2: `pip install -r requirements/brc.lock.txt && pip install -e . --no-deps` (pinned; use a venv).
- B5 has its own environment because the SiLA 2 stack pins different packages: `python -m venv lab/.venv && lab/.venv/bin/pip install -r requirements/lab.lock.txt`.
- B6: `requirements/discovery.lock.txt` (includes torch and transformers, large). The B6 tests only need numpy, pandas and scikit-learn, which the root environment already has.
- B2 serving, the bundle and the live eval need a Databricks workspace (the project ran on Free Edition) and the Databricks CLI with a profile named `brc`. Nothing else in this list needs a network or an account.
- A ready-made container is in `.devcontainer/`.

### Data
`bash scripts/get_data.sh` downloads the IDRC 2002 Shootout `.mat` file into `data/raw/` (gitignored; the source states no licence, so it is never committed). B2's corpus is synthetic and generated in the repo.

### Check everything (offline, about 3 minutes)
```
python scripts/check.py            # or ./check.sh ; add --strict to fail on skipped steps
```
Runs ruff, mypy on `src/brc`, and pytest with coverage for the root, `lab/` and `discovery/` suites. If B5 or B6 live in separate environments, set `BRC_PYTHON_LAB` and `BRC_PYTHON_DISCOVERY` to their interpreters. Live-endpoint tests are marked (`evalgate`, `llm`) and never run here. CI runs the same command (`.github/workflows/ci.yml`); the live eval gate is a separate manual workflow (`evalgate.yml`) that needs Databricks service-principal secrets, documented in the file.

### B1: train and score locally (no Databricks)
```
python scripts/run_local.py assay hardness     # trains PLS, fits the drift monitor, calibration transfer, writes docs/results/b1_local_results.json
python -m pytest tests/test_drift.py tests/test_model_gate.py -q
```
Scoring a held-out instrument-2 batch and reading the T2/Q flags is shown in [docs/operations/incident-2026-12-09-postmortem.md](docs/operations/incident-2026-12-09-postmortem.md) (`scripts/staged_incident.py`).

### B2: deviation agent
The unit tests (tools, guardrails, approval rules, schema contracts) run offline: `python -m pytest tests -q`. The agent itself calls a Databricks foundation-model endpoint, so a live run needs the workspace: follow [docs/runbook-b2.md](docs/runbook-b2.md) (bundle deploy, build the knowledge base, `python eval/run_eval.py --endpoint <llm>`, register, `scripts/deploy_endpoint.py`). `python scripts/load_test.py b2 --n 5` measures the deployed endpoint.

### B5: lab-instrument agent, fully offline
```
cd lab
python -m pytest -q -m "not llm"                 # 49 tests: SiLA 2 simulators, MCP tools, approval gate
python -m pytest tests/test_e2e.py -v -s         # the whole flow with a scripted (stub) LLM through the real MCP protocol and simulators
python -m brc_lab.mcp_server --state state       # stdio MCP server with 12 demo samples
python -m brc_lab.approve req-xxxx --approver <your id> --state state
```
With a real model, `lab/eval/run_eval.py` needs the Databricks profile (see [docs/b5-lab-agent.md](docs/b5-lab-agent.md)).

### B6: antibody developability
```
cd discovery
python -m pytest -q                              # splits, features (offline; two tests skip without the downloaded TDC files)
python scripts/make_table.py                     # re-renders the committed results/results.json as tables
```
Re-running the experiments (`scripts/embed.py`, `scripts/run_experiments.py`) needs the TDC files and downloads ESM-2 weights at pinned revisions. See [docs/b6-antibody-developability.md](docs/b6-antibody-developability.md).

### Quality, security and operations evidence
- Coverage, lint and typing are enforced by `scripts/check.py`; `.pre-commit-config.yaml` adds whitespace, private-key and gitleaks hooks.
- [docs/operations/security-scan.md](docs/operations/security-scan.md): gitleaks over history, bandit, pip-audit, SBOMs in `sbom/`, and the history audit.
- [docs/operations/load-test.md](docs/operations/load-test.md): measured latency of both endpoints.
- [docs/operations/incident-2026-12-09-postmortem.md](docs/operations/incident-2026-12-09-postmortem.md): a staged data-feed fault caught by the drift monitor.
