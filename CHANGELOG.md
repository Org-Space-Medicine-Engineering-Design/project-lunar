# Changelog

All notable changes to the active LUNAR workflow are documented here. The Data Challenge submission baseline is preserved separately by its release tag; later changes must not alter or redefine that record.

## Unreleased

### Added (exploratory / post-submission)

- NHANES reference builder (`scripts/NHANES/nhanes_reference_builder.py`): one row per participant from the CDC BIOPRO `.xpt` files, 2001-2002 LBDS* names, first exam only, 2017-2018 counted once, 2007-2008 and 2021-2023 added, globulin and ratios re-derived; linked by SEQN to sex, age, pregnancy and survey design, with optional self-reported conditions. 73,478 participants (60,882 in the repository cycles).
- Dynamic reference population (`scripts/NHANES/reference_population.py`): user-defined age, sex, pregnancy, condition and cycle criteria; refits means, SDs, covariance, inverse and empirical distance percentiles, with held-out calibration. Scenario run in `output/exploratory/reference_population/`.
- Self-reported health conditions filled in the linked reference from the public CDC questionnaires, a reference with no reported condition (R7), and a check that the 14 markers move in the expected direction in disease subgroups (`scripts/validation/check_condition_marker_directions.py`, `output/exploratory/nhanes_condition_check/`).
- 1999-2000 kidney disease read from KIQ020 (`KIQ.xpt`), so R7 and the healthy references include 1999-2000; healthy vs disease reference check on the 14-marker panel (`scripts/cross_dataset/run_healthy_vs_disease_reference.py`, `docs/validation/healthy-vs-disease-reference.md`).
- Review follow-up on the NHANES reference: the 2017-March 2020 examination weight is carried as WTMECPRP, and `select_reference` warns when a condition filter has only "unknown" values. No result changes.
- Reconciliation of the NHANES extraction workflows (`scripts/validation/reconcile_nhanes_extraction.py`, `output/exploratory/nhanes_reconciliation/`). See `docs/validation/nhanes-reference-population.md`.

## hrp-data-challenge-v1.0.0 — Data Challenge submission baseline

### Fixed scientific scope

- Public-proxy demonstration using NHANES 1999–2018 as the terrestrial reference, UTMB Bed Rest Campaign 1 as the ground analog, and Inspiration4 as the operational spaceflight example.
- Seventeen harmonized biochemical variables evaluated at the participant-by-phase level.
- NHANES-referenced z-scores, Mahalanobis distance using the NHANES reference covariance matrix, and 1,000 reference-bootstrap resamples.
- No imputation of unavailable measurements; outputs are descriptive context, not causal or clinical conclusions.

### Frozen materials

- Repository code, configuration, documentation, data organization, and generated outputs at the release commit.
- Submission record described in `archive/hrp-data-challenge-v1.0/SUBMISSION_MANIFEST.md`.

### Post-submission policy

- Improvements must be made through a reviewed pull request to `main`.
- Method, input-data, output, or interpretation changes must be described in this file.
- The protected submission tag must never be moved, deleted, or used to represent later results.
