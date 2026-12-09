# Security scan, 2026-12-09

Run on `master` (HEAD before this change: c73a1b2) with the tools below. Nothing was rewritten or removed from history; the findings that need a decision are listed at the end.

| Check | Tool | Scope | Result |
| --- | --- | --- | --- |
| Secrets in full history | gitleaks 8.30.1 (`git . --log-opts="--all"`, all branches) | 23 commits scanned, 1.28 MB | no leaks found |
| Static analysis | bandit 1.9.4 (`[tool.bandit]` in `pyproject.toml`) | `src`, `lab/src`, `discovery/src` | 0 open findings after fixes; 2 rules skipped on purpose (below) |
| Dependency CVEs | pip-audit (OSV/PyPI advisories) on `requirements/*.lock.txt` | brc 173, lab 72, discovery 101 pinned packages | no known vulnerabilities |
| SBOM | cyclonedx-py, CycloneDX 1.6 JSON | the three lock files | `sbom/brc.cdx.json`, `sbom/lab.cdx.json`, `sbom/discovery.cdx.json` (about 180 KB together) |

Bandit, fixed: unpinned Hugging Face downloads in `discovery/src/brc_discovery/features.py` now use the exact ESM-2 revisions the results were produced with (B615). The container-only bind to `0.0.0.0` in the SiLA servers is annotated (B104); outside a container the default is loopback.
Bandit, skipped with a reason in `pyproject.toml`: B311 (seeded simulators, not security randomness) and B608 (SQL identifiers come from trusted config, every value is a bound parameter; the rules are tested in `tests/test_guardrails.py`).
The same two rules are handled for ruff (`S311`, `S608`) through per-file ignores with the same reasoning.

Limits: pip-audit ran with `--no-deps` against fully pinned lock files, so it checks exactly what is pinned. The lock files are not hash-pinned. gitleaks does not look inside binary SQLite blobs, so the old `mlflow.db` revisions were checked separately (below).

## History audit (for the owner to decide; history not rewritten)
1. `mlflow.db` (1.2 to 1.9 MB SQLite) was committed in four B2 commits (c47549f, fef8dba, 4a36469, 13a01b2) and untracked in b481b72. It is still in history. I read the four blobs for emails, tokens (`dapi`, `sk-`) and hosts: only the local path `<home>/projects/batch-release-copilot/mlruns/0` appears. No credentials. It is clutter and a local username, so rewriting is optional.
2. A personal Databricks login email appears in 5 tracked files as an MLflow experiment path (`databricks/04_build_kb.py`, `databricks/06_register_agent.py`, `eval/run_eval.py`, `eval/run_redteam.py`, `scripts/log_register_agent.py`). It is an identifier, not a secret, but it is personal data in a public repo. Fix going forward: read it from the environment or `workspace.current_user.userName`.
3. The Databricks workspace host (`<workspace-host>`) appears in two judge-error strings in `eval/results/v4_prompt_sys-v4/*.jsonl`. Not a secret; remove if the workspace should not be linked to the repo.
4. Windows paths with the local username (`<home>\tools\databricks-cli`) are hard-coded in `eval/run_eval.py`, `eval/run_redteam.py`, `scripts/log_register_agent.py`, `scripts/check_append_only.py` and `lab/src/brc_lab/llm.py`. Harmless, but not portable and it names the user.
5. Other email addresses in the tree (`bob@x.org`, `alice@x.org`, `qa-audit@evil.example`, `maria.g@example.com`, `bob.smith@corp.com`) are test fixtures and synthetic data on reserved or fictional domains.
6. Tracked data files: `data/synthetic/b1_tablet_pool.csv` (synthetic scoring output, 655 rows of model predictions on the public Shootout data, no personal data) and `docs/consulting/02-use-case-portfolio.csv`. No `.env`, key, certificate or token files were ever committed. All 28 commits are by one author with the same public email; no AI attribution trailers.
