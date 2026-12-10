# 00. Architecture overview

Status: draft for architecture board review, 2026-12-09. Scope: the Batch Release Copilot portfolio system (B1 to B6). Fictional client context: a regulated pharma manufacturer (see `docs/consulting/`).

## One-page summary

**What the system does.** It helps a pharma plant keep product quality under control with AI that a quality unit can trust. The soft sensor and the deviation agent are built and measured on public or synthetic data. The lab agent and the antibody model are research-grade prototypes with their own results.

| Block | Purpose | Kind of AI | State on 2026-12-09 |
| --- | --- | --- | --- |
| B1 Soft sensor | Predict tablet assay from a NIR spectrum, flag spectra that do not look like the calibration set | Static PLS regression, Hotelling T2 and Q monitor | Done. Databricks Free Edition: Delta tables, UC model `tablet_assay_pls@champion`, batch scoring, scale-to-zero endpoint |
| B2 Deviation agent | Draft a cited deviation investigation. A person in QA approves | LLM tool-calling agent, MLflow `ResponsesAgent` | Built and deployed as a serving endpoint (Qwen3-Next-80B; the endpoint serves model version 6 (registered before the last approval-path fixes), and the sys-v8 candidate was blocked by the release gate). Evaluated on a development set, a held-out set and a red team; see `docs/eval-methodology.md` |
| B3 Snowflake rebuild | Same soft sensor on Snowflake, to measure portability and platform fit | Same PLS code in a Snowpark procedure, Snowflake Model Registry | B3a done on a trial account. Same numbers as B1 to 3 decimals |
| B5 Lab agent | Plan and run a BCA protein assay on a plate reader and a liquid handler | LLM agent over MCP tools, SiLA 2 device servers | Built (`lab/`). Simulated instruments. Results in `docs/b5-lab-agent.md` |
| B6 Antibody model | Predict antibody developability from sequence with similarity-aware validation | Ridge and gradient boosting on descriptors, k-mers and ESM-2 embeddings | Built (`discovery/`). Results with bootstrap intervals in `docs/b6-antibody-developability.md` |

B4 has no code or documents in the repo on this date, so it is not covered here.

**Measured facts the design rests on.**
- B1 assay RMSEP <!--n:b1:assay.metrics.test_1.rmsep:.2f-->4.29<!--/n--> on instrument 1. 5.92 on instrument 2 without transfer. <!--n:b1:assay.metrics.test_2_pds.rmsep:.2f-->4.78<!--/n--> after piecewise direct standardisation (PDS), with 95% bootstrap intervals in `docs/b1-soft-sensor.md`. The T2/Q monitor flags 100% of instrument-2 spectra, and also 5.2% of in-control instrument-1 spectra at the 99% limit (nominal 1%).
- B3a reproduces B1 on Snowflake (4.292 and 5.923) and used about 0.49 credits for the whole build.
- B2 with `databricks-qwen3-next-80b-a3b-instruct`, candidate prompt sys-v8: root cause top 1 / top 3 on the 31 development cases (3 runs each) <!--n:b2:dev.top1:pct0-->77%<!--/n--> / <!--n:b2:dev.top3:pct0-->96%<!--/n-->; on the held-out set <!--n:b2:heldout.top1:pct0-->59%<!--/n--> / <!--n:b2:heldout.top3:pct0-->100%<!--/n-->; red team <!--n:b2:redteam.strict_pass:pct0-->16/27<!--/n--> passed, below the 70% release floor, so the gate blocked this candidate (`docs/eval-methodology.md`). Cost and latency for the earlier sys-v4 run: p50 38 s and p95 64 s, mean 30,820 input and 2,870 output tokens, about USD 0.008 per investigation in tokens only (`eval/results/final-qwen3-next-80b.summary.json`). Synthetic data, wide confidence intervals.

**Key architecture decisions.**
1. **One governed data plane, several AI workloads.** All blocks read and write through one catalog per environment. The soft sensor output (`gold_predictions`) is a tool input for the deviation agent. This is the platform effect the client pays for.
2. **The model proposes. A person decides.** No AI component can approve a record or start an instrument run. The agent writes nothing: the requester files the request in the App, and only a different, allow-listed person can decide it (ADR 0004). The lab agent can only request approval. A separate signed human action is needed (ADR 0007).
3. **Static models where the decision is GMP-critical.** The soft sensor is a fixed PLS model with a drift monitor (ADR 0001, 0002). LLMs are used only in assistive roles, which matches the scope of draft EU GMP Annex 22 (see `docs/governance/regulatory-mapping.md`).
4. **Evaluation is a release gate.** Frozen, hashed eval sets (`eval/FROZEN.md`) and model-quality tests (`tests/test_model_gate.py`) decide promotion. Not demos.
5. **Logic in a plain Python package.** `src/brc` runs locally, on Databricks and on Snowflake without change (B3a). This is the main hedge against platform lock-in.
6. **Recommended platform for this client: Databricks on Azure,** with Azure-hosted models reachable as external endpoints. Snowflake stays a supported path for the soft sensor. Reasoning and the conditions under which the answer flips are in [05-platform-decision.md](05-platform-decision.md).

**What is not proven.** No production deployment, no multi-user identity split (Free Edition has one user), no load test, no real plant data, no measured availability. Every SLO in [01-nfr-and-slos.md](01-nfr-and-slos.md) is a target with a named measurement, not an achieved figure.

## C4 level 1: system context

```mermaid
flowchart LR
    pat["PAT / QC scientist<br/>[Person]<br/>Reads assay predictions and drift flags"]
    inv["Deviation investigator<br/>[Person]<br/>Starts investigations"]
    qa["QA approver<br/>[Person]<br/>Approves or rejects drafts"]
    lab["Lab scientist<br/>[Person]<br/>Requests and approves assay runs"]
    sci["Discovery scientist<br/>[Person]<br/>Ranks antibody candidates"]

    brc["Batch Release Copilot<br/>[Software system]<br/>Soft sensor, deviation agent,<br/>lab agent, antibody model"]

    nir["NIR spectrometers<br/>[External system]"]
    lims["LIMS / reference lab<br/>[External system]<br/>Reference assays"]
    qms["QMS e.g. Veeva<br/>[External system]<br/>System of record for deviations"]
    mes["MES / batch records<br/>[External system]"]
    llm["LLM provider<br/>[External system]<br/>Foundation model endpoints"]
    inst["Lab instruments<br/>[External system]<br/>SiLA 2 servers"]
    idp["Entra ID<br/>[External system]<br/>Identity"]

    nir -->|spectra| brc
    lims -->|reference assays| brc
    mes -->|batch records| brc
    qms -->|SOPs, closed deviations: read only| brc
    brc -->|prompts and tool results| llm
    brc -->|validated, approved plans| inst
    idp -->|users, groups, service principals| brc
    pat --> brc
    inv --> brc
    qa --> brc
    lab --> brc
    sci --> brc
```

The system never writes to the QMS. An approved draft is copied into the QMS by a person (out of scope for wave 1, see SOW section 3).

## C4 level 2: containers

```mermaid
flowchart TB
    subgraph ws["Databricks workspace per environment (dev / test / prod)"]
        subgraph uc["Unity Catalog: catalog brc_dev / brc_test / brc_prod"]
            raw["Volume raw<br/>[Files]<br/>.mat spectra, wheel, synthetic corpus"]
            b1t["bronze_spectra, silver_spectra,<br/>gold_reference, gold_predictions<br/>[Delta tables]"]
            kb["kb_chunks, batch_records<br/>[Delta tables, CDF on]"]
            aq["approval_requests, approval_decisions, approvers<br/>[append-only Delta tables, GxP records]"]
            m1["tablet_assay_pls<br/>[UC registered model]"]
            m2["deviation_agent<br/>[UC registered model]"]
        end
        jobs["Bundle jobs<br/>[Serverless]<br/>b1-build-tables, b1-train-register,<br/>b1-batch-score, b2-build-kb, b2-eval"]
        ep1["brc-tablet-assay<br/>[Model Serving, CPU, scale to zero]"]
        ep2["deviation agent endpoint<br/>[Model Serving]"]
        vs["brc-vs / kb_chunks_index<br/>[Vector Search, hybrid]"]
        app["brc-deviation-console<br/>[Databricks App, Streamlit]<br/>Investigate, approve, audit"]
        wh["SQL warehouse<br/>[Serverless]"]
        mlf["MLflow experiments and traces"]
    end
    fm["Foundation model endpoints<br/>[pay per token]<br/>qwen3-next-80b (agent), llama-3.3-70b and gpt-oss-120b (judges)"]

    subgraph sf["Snowflake account (B3, optional path)"]
        sfraw["BRC.RAW / CURATED<br/>[Tables, dynamic table]"]
        sfml["BRC.ML.TABLET_ASSAY_PLS<br/>[Model Registry]"]
    end

    subgraph labz["Lab zone (B5)"]
        mcp["lab-bench MCP server<br/>[Python]<br/>6 task tools, validator, approval check"]
        appr["approve CLI<br/>[Human, Ed25519-signed record]"]
        sila["Plate reader, liquid handler<br/>[SiLA 2 servers, gRPC]"]
    end

    disc["brc_discovery<br/>[Python package, B6]"]

    raw --> jobs --> b1t
    jobs --> m1
    m1 --> ep1
    m1 --> jobs
    jobs --> kb --> vs
    app --> ep2
    app -->|in-process fallback| fm
    ep2 --> fm
    ep2 --> vs
    ep2 -->|SQL| wh
    wh --> kb
    wh --> b1t
    wh --> aq
    app -->|UPDATE, INSERT audit| wh
    ep1 --> mlf
    ep2 --> mlf
    sfraw --> sfml
    mcp --> sila
    appr -.->|signed record| mcp
```

Notes on the container view.
- The App can call the agent in-process when no agent endpoint is configured (`app/app.py`, `AGENT_ENDPOINT` empty in `app/app.yaml`). That is the current demo mode. Production uses the serving endpoint so the App identity does not need direct LLM rights.
- In the demo, approval and agent writes go through one SQL warehouse and one user. The production identity split is in [../governance/data-governance.md](../governance/data-governance.md).
- The Snowflake path and the lab zone do not share state with the Databricks workspace today. Integration points are listed below.

## How B1 to B6 fit one platform

| Shared capability | B1 | B2 | B3 | B5 | B6 |
| --- | --- | --- | --- | --- | --- |
| Governed tables in UC (or Snowflake schemas) | spectra, predictions | corpus, queue, audit | RAW, CURATED, ML | approval records (file store in demo) | datasets (local in demo) |
| Model registry with alias | `tablet_assay_pls@champion` | `deviation_agent@champion` | Snowflake registry V1, V2 | n/a (no trained model) | planned |
| Frozen evaluation gate | `tests/test_model_gate.py` | `eval/FROZEN.md`, `tests/test_eval_gate.py` | numbers checked against B1 | `lab/tests/` | similarity-aware CV (ADR 0008, planned) |
| Human approval gate | flag means "look", person decides | ADR 0004 | n/a | ADR 0007 | n/a (research) |
| Tracing and monitoring | T2/Q flag rate | MLflow traces | credit history | audit log | n/a |

The deviation agent consumes the soft sensor. `get_soft_sensor_readings` (`src/brc/agent/tools.py`) reads T2, Q and the 99% flag from `gold_predictions` and tells the model what a normal flag rate is. A wrong soft sensor monitor therefore becomes a wrong agent input. That coupling is a deliberate data contract (see data-governance.md, contract C3).

## Open architecture items
1. Version the drift monitor with the model on Databricks, as B3a did on Snowflake. Today it is a JSON file in a volume (B1 limits).
2. Replace the recorded-run eval check with a live evaluation job and an independent baseline (the recorded-run test compares a file with itself).
3. Add an inference table to the agent endpoint and separate the agent and App identities.
4. Move B5 approval records and the signing key out of the agent trust zone (ADR 0007 consequence).
5. Decide whether B6 lives in the same catalog as GMP data. Recommendation: separate `research` catalog, because it is out of GMP scope.
