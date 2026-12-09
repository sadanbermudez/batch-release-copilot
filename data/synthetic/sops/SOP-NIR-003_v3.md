<!-- SYNTHETIC — created for demonstration. Fictional company, product and data. -->
# SOP-NIR-003 v3: At-line NIR measurement of tablets (soft sensor)

- doc_id: SOP-NIR-003
- version: v3
- status: current
- effective_from: 2026-04-01
- effective_to: open

## 1 Purpose

This SOP defines the at-line near-infrared (NIR) measurement used as the tablet assay soft sensor on Line 1 and Line 2. Tablets are taken from the press chute and measured in transmission on a benchtop spectrometer in the at-line booth next to the press. It is not an in-line probe.

## 5.1 Sampling and measurement

Five tablets per batch are taken (start, two in the middle, two at the end of compression) and measured in the tablet holder. The operator records the spectrometer id and the tablet ids in the batch record.

## 6.1 Holder window inspection

Before each batch the operator inspects the glass window of the tablet holder for powder film or scratches and records the result.

## 6.2 Holder window cleaning interval

The tablet holder window must be cleaned with isopropanol wipes at least every 2 batches. The operator records the date and the number of batches since the last cleaning. A window not cleaned within this interval is a deviation.

## 7.1 Use of NIR results

The NIR assay is an in-process indication. It does not replace the HPLC release assay. Alert limit 97.0% and action limit 96.0% of label claim (inside the 95.0 to 105.0% release specification). A mean below the action limit triggers a check of the holder window and the spectrometer before any process adjustment.

## 7.2 Drift flags

A tablet whose spectrum carries a Q or T2 flag at the 99% limit is measured once more. If 2 or more of the 5 tablet spectra are still flagged, the NIR result for that batch is not used. (In validation about 5% of in-specification tablets were flagged, so a batch with good product is withheld about 3% of the time; one flag alone is expected and is not a deviation.) QA is informed and the cause is investigated (window, instrument, material).
