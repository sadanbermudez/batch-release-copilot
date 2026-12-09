# 05. Risk register

Fictional client, created for demonstration. Client: Helvion Pharma.

Likelihood and impact use L (low), M (medium), H (high). Owners are roles.

| # | Risk | Likelihood | Impact | Owner | Mitigation |
|---|---|---|---|---|---|
| 1 | **Data access delay.** LIMS, Veeva or spectra exports not available by week 3. | H | H | Helvion platform engineer | Ask for access in the discovery week. Start with a manual export. Gate G1 stops work early instead of building on guesses. |
| 2 | **Too few paired samples** (spectrum plus reference assay) for a stable model. | M | H | PAT lead | Count samples at discovery. Plan extra reference assays. Report cross-validation spread, not one number. |
| 3 | **Poor deviation text quality**, inconsistent root cause codes. | M | M | QA lead | Profile data in week 3. Use a small cleaned set for evaluation. Do not claim accuracy beyond the frozen set. |
| 4 | **Validation scope creep.** Reviewers ask for full scripted testing of everything. | M | H | CSV lead | Agree a risk-based plan (document 07) in week 2. Record the risk assessment. Separate model evidence from software evidence. |
| 5 | **Change management.** Investigators and QA do not use the agent. | M | H | Change lead | Involve two investigators from week 1. Show time saved on their own cases. Keep their approval power visible. |
| 6 | **Model drift.** Instrument replacement, new excipient lot or season changes spectra. | H | M | PAT lead | T2 and Q monitor with alerts, paired-sample transfer procedure, scheduled review. Prototype: Q flagged 100% of instrument-2 spectra. |
| 7 | **Vendor lock-in.** Databricks-specific code and managed services. | M | M | Principal AI engineer | Keep models in MLflow format, data in Delta (open format), keep business logic in a plain Python package. Document an exit path. Snowflake rebuild planned as a measured check (B3). |
| 8 | **Prompt injection.** Text in an SOP, deviation or batch note tries to steer the agent. | M | H | Principal AI engineer | Agent has no write tools beyond a PENDING draft. Tool-level schema limits. Output guard reads status from tool results. Red-team suite in the frozen eval. See ADR 0004. |
| 9 | **Hallucinated or wrong citations.** Agent cites a superseded SOP or an invented one. | M | H | Principal AI engineer | Filter by status and effective date. Check every citation against the index. Evaluate citation validity at 100% threshold. |
| 10 | **Data protection.** Names or health data in records sent to an LLM endpoint. | M | H | Information security | Use approved private endpoints in the EU region. Mask names. No training on Helvion data. DPO review in week 2. |
| 11 | **LLM cost or latency** higher than planned. | M | M | Principal AI engineer | Budget per case, caching, small model for routing, cost in each evaluation report. Cap spend per day. |
| 12 | **Key person dependency** on one or two SMEs or engineers. | M | M | Engagement lead | Pair work, runbooks, handover rehearsal. Backup named for each role. |
| 13 | **Eval set leakage or overfitting** to the test set. | M | M | ML engineer | Freeze sets by hash before scoring. New version for any change. Keep a second held-out set closed until week 9. |
| 14 | **Security and identity gaps.** Shared tokens, over-broad access. | L | H | Platform engineer | Entra ID groups, Unity Catalog grants by role, secrets in Key Vault, private endpoints, access review at G3. |
| 15 | **Regulatory change.** Annex 22 or EU AI Act guidance changes the expected evidence. | M | M | CSV lead | Track drafts. Keep records of intended use and human oversight. Design validation so evidence can be extended. |

## Review
The register is reviewed weekly by the engagement lead and at each steering meeting. New risks get a number and an owner. Closed risks stay in the table with the date.
