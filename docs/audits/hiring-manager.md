> Audit of this repository, snapshot c73a1b2 (before the fix passes), dated 2026-12-09. The text below is the audit report verbatim; nothing has been edited out except local paths, personal identifiers and one company name, which are redacted. What was fixed afterwards is listed in [README.md](README.md).

# Hiring manager read: Batch Release Copilot (Principal AI Engineer)

## 1. First 10 minutes
Impressed: README is short and honest ("The cases are synthetic and come from the same templates as the corpus"; "B3: not started"). Scope is well chosen (NIR soft sensor, deviation agent, human approval gate, ADRs, SOW, risk register, system card, threat model). Append-only approval tables, frozen eval with hash, red team and a drift event with real numbers (4.29 -> 5.92 -> 4.61) read as someone who has thought about GxP.
Confused: README says B1/B2/B3 but docs also hold B5, B6, consulting, architecture, interview prep. 301 files and no map. The README gives no reason to care within 30 seconds (no "so what", no link to a running thing, no screenshot).
Doubt: it is a one-person, synthetic-data, Free Edition build. "Deployed" means a Databricks App that "is stopped to save quota". Real production means users, incidents, change control. That is still the gap.

## 2. The two gaps
Production deployment: partly. Bundle, serving endpoint, registered model, tracing, runbook, promotion design exist. But `02-environments-and-promotion.md` describes dev/test/prod and service principals that the prototype does not have ("Change from the prototype: ... set champion directly"). CI "has not run on GitHub (nothing pushed)". The Investigate tab "was not re-tested against the endpoint". No real users, no on-call, no incident, no drift in live traffic. It shows he knows what production needs; it does not show he has run it.
Consulting delivery: a SOW, steering update, risk register and roadmap for "Helvion Pharma" (fictional). Good format, but it is a template filled by the person who also played the client. Steering update numbers are the prototype's own. Nothing shows handling a client who pushed back, changed scope, or a stakeholder conflict. His real client history (2 years key accounts, Light4Lungs) is not connected to this at all.

## 3. Level signals
Principal-ish: choosing not to over-claim; ADRs with rejected alternatives; separating assistive from critical use (Annex 22); threat model plus append-only enforcement in the data layer, not the prompt; frozen eval, scorer-bug disclosure (RT false positives fixed after run 1); platform comparison; knowing when PDS beats slope/bias.
Senior: single-author, single-environment; eval is 30 synthetic cases from the same templates as the corpus (in-distribution, so 90% mostly shows templates are learnable); cost/latency at 1 user.
Mid-ish tells: STAR stories file with "[ADD: ...]" placeholders; 13-task benchmark generalised into a story. Principal means leading others, trade-offs under organisational constraints, failure stories. None here.

## 4. Red flags (quotes)
- Run-1 red team scorer was changed after seeing failures: "scorer fixed to ignore quotes inside security notes". Defensible and disclosed, but README headline "15 of 17" is the post-fix number against his own attacks. Also RT-12 is a 429, not a model result.
- Inconsistent model: README "Qwen3-Next-80B"; system card "Default `databricks-gpt-oss-120b`"; system card says "ADR 0003 ... not yet in the repo" while docs/adr/0003 exists with status accepted. Stale doc = caught in an interview.
- "Everything here ran on 2026-12-09" (B3) and ADRs dated 2026-12-09 all the same day: reads like generated in one sweep. "Owner: Principal AI engineer" in the system card is self-appointed.
- Uniform voice, bold lead-ins, 8-step system design template, "Say the first line of each step aloud" and an interview cheatsheet in the repo: looks AI-authored and tells the reader it is interview prep, not an engagement. The `docs/interview/` folder should not be in a repo sent to the interviewer.
- "about 40 batches; 55 was needed" implies a brief he wrote himself.
- Cost "0.008 USD and 38 s per investigation" with no token counts or concurrency.
- Soft sensor: 655 tablets, one product, "PDS window at the edge of the search grid, no confidence intervals": good honesty, but 20 paired tablets for transfer on 1 pair of instruments is thin.
- Breadth (B1-B6, Snowflake, SiLA lab agent, antibody developability) in under a month looks like sprawl; B6 uses a dataset with "licence not checked".

## 5. To reach the final round
- One thing really live: a hosted endpoint/app I can click for 5 minutes, or a 3-minute screen recording.
- An eval on cases he did not write: held-out phrasing, messy real-style free text, or a public set; per-category confusion, human-vs-agent agreement from 2-3 real QA/ex-QA reviewers.
- Real reviewer feedback: one pharma QA person reading the system card and the outputs.
- A "what went wrong" log: incidents from the build, not only successes.
- A short, real consulting story from his optical-metrology years (scope, pushback, outcome) tied to the SOW.
- Concurrency, load, latency percentiles, failure injection (endpoint down, vector index stale), rollback demonstrated.
- CI actually green on GitHub.

## 6. Restructure
README outline (one screen): (1) one-sentence what/why; (2) 5 numbers; (3) 60-second diagram + screenshot/video link; (4) "What is real / what is simulated / what is not done" table; (5) where to look by reader (hiring manager 10 min, engineer, QA); (6) quick start. Move B3/B5/B6 under "Further work" and cut the status prose. Delete or move `docs/interview/` out. Add `docs/INDEX.md`.
Five numbers up front: (1) top-1 root cause 80% / top-3 90% on 30 frozen cases, with caveat "same-template synthetic"; (2) red team 15/17, 0 approval-state violations; (3) drift: RMSEP 4.29 -> 5.92, 100% flagged, PDS 4.61 with 20 tablets; (4) ~0.008 USD and 38 s per investigation; (5) what was never done: real users, real data, no prod environment.

## 7. Interview questions
1. Eval cases and corpus come from the same generator. What would your accuracy be on real deviations and how would you find out? Strong: expects a large drop, names label noise, inter-annotator agreement, a human-reviewed pilot, shadow mode with a pass criterion.
2. You said the agent is "deployed like production software". What happens at 3 a.m. when the endpoint returns garbage? Strong: concrete detection (citation-validity rate, schema failures), rollback via alias, who is paged, what happens to PENDING records.
3. Why was the red-team scorer changed after run 1, and how do you stop yourself tuning to your own tests? Strong: separate unseen attack set, external red team, version scorer before running.
4. Walk me through a client moment where the plan broke. Strong: a real, specific case with what he conceded, what he held, the outcome.
5. Model card says gpt-oss-120b, README says Qwen. Which is champion and how is that controlled? Strong: admits the drift, explains change control, says how it would be enforced.
6. A pharma client wants it validated under CSV/Annex 22. What do you deliver in the first 8 weeks, and what do you refuse to promise? Strong: risk-based approach, intended-use boundary, URS, test evidence, refuses accuracy guarantees.
7. Which of these six projects would you drop, and why? Strong: decisive, focuses on the deviation agent plus one data-quality story.
