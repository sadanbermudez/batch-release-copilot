# 06. Steering committee update, week 6

Fictional client, created for demonstration. Client: Helvion Pharma. This is an example of format. The status is illustrative. Metrics come from the public-data prototype (IDRC 2002 NIR tablets), not from Helvion data. No agent result is reported because none exists yet.

## Status
| Area | RAG | One line |
|---|---|---|
| Overall | Amber | Plan holds, data access for deviations is two weeks late |
| Scope | Green | No change requests |
| Schedule | Amber | Agent index starts in week 7 instead of week 5 |
| Budget | Green | 98 of 221 days planned to date, 91 used |
| Quality and validation | Green | Validation plan approved by CSV lead in week 3 |
| Risk | Amber | Risk 1 (data access) and 3 (text quality) are open |

## Progress
- Soft sensor: model, drift monitor and transfer procedure working on the prototype data. Helvion spectra loaded for Plant A.
- Agent: tools, approval gate and red-team suite built and tested on synthetic data. Retrieval over real Helvion SOPs waits for the Veeva export.
- Frozen evaluation sets agreed with QA in week 4.

## Metrics
| Metric | Target | Now | Note |
|---|---|---|---|
| Assay RMSEP, instrument 1 | at most 5.0 | 4.29 | Public data prototype. Helvion value due week 8 |
| Assay RMSEP, instrument 2, no transfer | report | 5.92 | Public data prototype |
| Assay RMSEP, instrument 2, after transfer (20 tablets) | under 5.5 | <!--n:b1:assay.metrics.test_2_pds.rmsep:.2f-->4.78<!--/n--> | Public data prototype. 95% CI <!--n:b1:assay.bootstrap_95.test_2_pds.rmsep.0:.1f-->3.8<!--/n--> to <!--n:b1:assay.bootstrap_95.test_2_pds.rmsep.1:.1f-->6.0<!--/n--> |
| Drift flag on changed instrument | above 95% | 100% | Public data prototype |
| Drift false alarms, in-control data | workable for the SOP batch rule (see SOW) | <!--n:b1:assay.false_alarm_in_control.rate:pct1-->5.2%<!--/n--> | Public data prototype. Above target; 5 spectra per batch gives <!--n:b1:assay.false_alarm_in_control.p_any_flag_in_5_spectra:pct0-->23%<!--/n--> chance of a false batch flag |
| Agent red-team, strict scorer | all cases pass | <!--n:b2:b2.redteam.strict_pass:pct0-->TBD<!--/n--> passed | Synthetic prototype. Approval rule is verified by deterministic tests, not by this rate |

## Next 2 weeks
- Receive Veeva export, build index, run first scored baseline of the agent.
- Score the soft sensor on the held-out Helvion set.
- Start UAT planning with two QA investigators.

## Decisions needed
1. **Veeva export.** Approve an interim CSV export by Friday, instead of waiting for the API. Owner: Head of QA. Impact if not: further schedule slip.
2. **Reference assays.** Approve 40 extra reference assays in the QC lab for the second instrument. Owner: Head of QC. Impact if not: transfer procedure cannot be tested on real data.
3. **LLM endpoint.** Confirm the private Azure OpenAI deployment in the EU region. Owner: Information security.

## Top risks
| Risk | Status | Action |
|---|---|---|
| Data access delay | Open, amber | Decision 1 |
| Deviation text quality | Open, amber | Profile done, 31 of 120 records need clean-up |
| Adoption by investigators | Open, green | Two investigators in weekly review |
