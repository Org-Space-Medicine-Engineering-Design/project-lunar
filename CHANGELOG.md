# Changelog

All notable changes to the active LUNAR workflow are documented here. The Data Challenge submission baseline is preserved separately by its release tag; later changes must not alter or redefine that record.

## Unreleased

Changes after the frozen baseline will be added here under an appropriate heading.

### Input data (draft, pending the derived-marker decision)

- NHANES reference rows for the Mahalanobis scripts: 2001-2002 ALP, total bilirubin and creatinine read from `LBDSAPSI`, `LBDSTB`, `LBDSCR`; 2001-2002 second-exam rows excluded (first exam only); 2017-2018 rows excluded because the same participants are re-issued in the 2017-March 2020 pre-pandemic file. Reference N 60,418 → 60,881.
- With the 14 measured markers or with cohort ratios re-derived from components, distances change by at most 0.05. With the submitted 17-marker panel, the fix makes the BUN/Cr covariance direction exactly singular, so it should be merged with or after the derived-marker decision. Committed outputs are not regenerated yet. Details and comparator: `docs/validation/nhanes_reference_loading.md`.
- `lunar_full_reference_mahalanobis.py` falls back to openpyxl when `artifact_tool` is not installed (same sheets and values).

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
