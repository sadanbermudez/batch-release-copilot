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

## History audit (history not rewritten here; the repository owner decides)
1. `mlflow.db` (1.2 to 1.9 MB SQLite) was committed in four B2 commits and untracked later. Reading the four blobs for emails, tokens (`dapi`, `sk-`) and hosts found only a local path. No credentials. It is clutter, so rewriting is optional.
2. Personal identifiers (a login email, a local user name in tool paths, a workspace host and a SQL warehouse id) were hard-coded in a few scripts and result files. They are identifiers, not secrets. The working tree now reads them from the environment (`DATABRICKS_CLI_DIR`, `BRC_WAREHOUSE_ID`, `BRC_MLFLOW_EXPERIMENT`, the `approver_email` and `warehouse_id` job parameters). Older commits still contain them until history is cleaned. Update, 2026-12-13: the published history was cleaned before release. A search of `main` finds no login email, no local user path, no workspace host and no `mlflow.db`.
3. Other email addresses in the tree (`bob@x.org`, `alice@x.org`, `qa-audit@evil.example`, `maria.g@example.com`, `bob.smith@corp.com`) are test fixtures and synthetic data on reserved or fictional domains.
4. Tracked data files: `data/synthetic/b1_tablet_pool.csv` (synthetic scoring output, 655 rows of model predictions on the public Shootout data, no personal data) and `docs/consulting/02-use-case-portfolio.csv`. No `.env`, key, certificate or token files were ever committed. No AI attribution trailers.
