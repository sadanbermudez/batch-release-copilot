# ADR 0007: MCP in front of SiLA 2, not instead of it

Status: accepted, 2026-12-09

## Context
The lab agent has to drive instruments (a plate reader and a liquid handler). Lab instruments increasingly speak SiLA 2: typed features, defined execution errors, gRPC. An LLM agent, on the other side, discovers and calls tools through MCP. Two questions: which protocol does the agent see, and where do the safety rules live?

## Decision
Two layers with different jobs.

- **SiLA 2 is the device layer.** Each instrument is a SiLA server (`sila2` 0.14, generated from feature XML). It owns device truth: state, physical limits (pipette range, well capacity, lid, temperature) and typed errors (`LidOpen`, `WellOverflow`, ...). It refuses a bad command even if every layer above it is wrong.
- **MCP is the agent layer.** One MCP server exposes six task-level tools (`get_status`, `plan_assay`, `validate_plan`, `request_run_approval`, `run_plan`, `read_results`). It talks to the instruments with SiLA clients. The agent never sees SiLA, gRPC or raw transfers.
- **Policy lives in MCP-side code, not in the model and not in the device.** Validation rules, the approval gate and the audit log are deterministic Python in front of the instruments. The device layer has no notion of "approved by a person"; the agent layer has no notion of "this pipette tip is missing".
- **There is no approve tool.** Approval is a separate human CLI that writes an Ed25519-signed record, using a private key the agent process does not hold (F2; was a shared HMAC key). The MCP server can only create a PENDING request and verify a signed one with the public key. Approvers come from an allow-list file with roles, identities are normalised, the agent identity can never approve, and the approval is claimed atomically (single use) after the plan hash is recomputed from the content that will run.

## Why not the alternatives
- *Expose SiLA features directly as MCP tools (one tool per SiLA command).* The model would be one prompt away from `RunTransfers` with arbitrary volumes. SiLA has no approval concept, so every call would be ungated. Rejected.
- *Give the agent a SiLA client library or generated code.* Same problem, plus a larger attack surface. Rejected.
- *Put the gate inside the SiLA servers.* Devices should stay simple and replaceable; approval policy is a site/process matter and changes more often than firmware. Kept as a possible second gate (a SiLA metadata field carrying the approval id), see limits in the doc.
- *Plain function calling with no MCP.* Works for one agent. MCP gives a typed tool list that any client (this agent, an IDE, a LIMS bot) can reuse, and the same server can be audited once.

## Consequences
- Three independent barriers to a bad run: validator (MCP side), approval gate (MCP side), device limits (SiLA side). Tests exercise each alone.
- Task-level tools keep prompts short and the trace readable: a run is 6-8 tool calls, not 200 transfers.
- Cost: two hops (MCP, then gRPC) and a mapping from SiLA `DefinedExecutionError` to a tool result. The mapping is small and tested.
- The agent no longer holds the signing key and refuses to start if it can read it. Residual limit: approval files, the public key and the allow-list still sit on the same host; if agent and approver run as the same OS user, file permissions do not stop a hostile agent from replacing the public key and allow-list. Separate OS accounts or hosts are needed (see limits in the doc and docs/security/fixes-b5.md).
