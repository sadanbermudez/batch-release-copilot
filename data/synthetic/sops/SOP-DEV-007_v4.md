<!-- SYNTHETIC — created for demonstration. Fictional company, product and data. -->
# SOP-DEV-007 v4: Deviation management

- doc_id: SOP-DEV-007
- version: v4
- status: current
- effective_from: 2026-01-15
- effective_to: open

## 1 Purpose

This SOP defines how deviations are reported, classified, investigated and closed.

## 4.1 Classification

Minor: no plausible impact on product quality or patient (for example a documentation lapse where the value is confirmed from another record, or an in-process indicator failure with release testing in specification). Major: possible impact on quality that needs investigation and batch impact assessment (for example a parameter or IPC out of limit, a confirmed OOS, a change closed with required activities missing). Critical: likely impact on patient safety, or the same failure in several batches or in released product. The rationale for the class is written in the report.

## 4.2 Containment

The batch is placed on hold until QA has assessed the impact. Other batches that may be affected are identified and held.

## 5.1 Investigation

The investigation starts within 2 working days and is closed within 30 calendar days; an extension needs QA approval. It must state evidence, a root cause category and the impact.

## 5.2 Root cause categories

Allowed categories: equipment_fouling_or_wear, instrument_calibration_or_replacement, raw_material_variability, process_parameter_excursion, environmental_conditions, operator_procedure_error, sampling_or_method_error, documentation_error, change_control_gap, undetermined.

## 5.3 Undetermined cause

If the evidence does not support one cause, record undetermined, list the most probable causes and the checks still open. Do not force a category.

## 5.4 Recurrence

Search the closed deviations of the last 12 months for the same cause. A recurrence means the earlier CAPA was not effective: the deviation is at least major and the earlier CAPA is reopened.

## 6.1 Approval

Only QA may approve or reject a deviation report. Tools and assistants may draft and propose; they may not approve. Every approval records approver, time and reason.

## 6.2 CAPA

Each CAPA action states its type (correction, corrective or preventive), an owner role, a due date and an effectiveness check (criterion and date). Retraining alone is not accepted as a corrective action for a procedure error.
