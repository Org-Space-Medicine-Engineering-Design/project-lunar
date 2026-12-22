# NHANES reference: extraction reconciliation, demographic linkage and dynamic reference population

Exploratory / post-submission. Prepared by Omar Rafael Pérez Gallardo (OMROS LAB) for the LUNAR M&M subgroup, 21 December 2026; health conditions and section 5 added 22 December 2026. Not a subgroup decision.

## Why

Three NHANES extraction workflows were in use in the subgroup, and they returned 60,418, 60,881, 60,882 and 73,478 reference participants. This record traces every one of those differences to individual participants (SEQN), checks the repository's combined CSV against the CDC `.xpt` files, and adds a builder and a selector so that every subgroup member can start from one corrected, demographically linked reference and choose the population with explicit criteria.

## Inputs

- `output/Workbooks/nhanes_biopro_all_cycles_combined.csv` at `main` `fb54a6b`.
- CDC BIOPRO `.xpt` files under `data/raw/NHANES/biopro_xpt/` (Git LFS objects of this repository; SHA-256 equal to the LFS object IDs).
- `data/raw/NHANES/first_pull_xpt/P_DEMO.xpt` (Git LFS) for 2017-March 2020 demographics.
- Demographics (DEMO) and health questionnaires (DIQ, BPQ, MCQ, KIQ_U, SMQ) for every cycle, downloaded from CDC on 22 December 2026 with `scripts/NHANES/fetch_nhanes_linkage_files.py`; SHA-256 values in `output/exploratory/nhanes_reference/linkage_files_SHA256.txt`. They replace the 11 November demographics extraction. The files themselves are not committed.
- Workflow code, each run unmodified: `main` `fb54a6b` (`lunar_full_reference_mahalanobis.load_nhanes`), PR #2 head `23bb72a` (`nhanes_reference_rows.select_reference_rows`), PR #9 head `6e503f8` (`run_bsa_reference_sensitivity.load_nhanes` + `complete_panel`), OMROS LAB 11 Nov 2026 (`lunar_ext.nhanes.build_clean_reference`).
- Phase profiles: PR #9 `output/exploratory/bsa_sensitivity/sample_phase_profiles.csv`.

## 1. Combined CSV vs CDC `.xpt`

For every source file in the combined CSV, the rows, the SEQN set and all 15 mapped marker values are identical to the CDC file (maximum absolute difference 0; no missingness mismatch). `BIOPRO_E` (2007-2008, 6,917 rows) and `BIOPRO_L` (2021-2023, 7,199 rows) are in `data/raw` but not in the combined CSV. One reading detail: an exact zero in SAS XPORT is read by pandas as about 5.4e-79; 27 total-bilirubin values in `BIOPRO_I` are such zeros and must be restored to 0 so that the log transform excludes them as the CSV-based workflows do.

## 2. Reconciliation of the four reference sizes

| Workflow | N (complete case) | Explanation, participant by participant |
|---|---:|---|
| `main` loader at `fb54a6b` | 60,418 | Counts 5,881 BIOPRO_J (2017-2018) participants that are re-issued in P_BIOPRO; keeps only 536 of 6,880 participants of 2001-2002, and for those the ALP, bilirubin and creatinine values come from the second exam |
| PR #2 (row selection) | 60,881 | 60,418 − 5,881 (BIOPRO_J) + 6,344 (2001-2002 restored from LBDS* names). 54,537 participants in both; ALP differs for 499, bilirubin for 376 and creatinine for 306 of the shared 2001-2002 participants because `main` takes them from the second exam |
| PR #9 (BSA sensitivity) | 60,882 | PR #2 + 1: SEQN 91187 (2015-2016) has no reported globulin (LBXSGB) but has TP and ALB; PR #9 re-derives globulin, PR #2 uses the reported value |
| OMROS LAB, 11 Nov 2026 | 73,478 | PR #9 + 6,362 (2007-2008) + 6,234 (2021-2023), the two cycles missing from the combined CSV |
| Independent rebuild from the CDC `.xpt` (this PR) | 60,882 / 73,478 | Same SEQN set as PR #9 (repository cycles) and as the OMROS LAB build (all cycles); values identical |

The 14-marker and the 17-marker (re-derived) complete-case sets are the same participants. With the NHANES-reported globulin, the 17-marker set loses SEQN 91187 only.

Proposed common starting point for the subgroup: the rebuild from `.xpt` with the three row corrections, re-derived globulin and ratios, and all eleven cycles (73,478), with the repository-cycle subset (60,882) kept as the bridge to PR #9.

Cycle check. Mean shifts by cycle (standardized units) reach 0.77 for some markers, for example creatinine in 1999-2000 and bilirubin, chloride and albumin in 2017-March 2020. 2021-2023 sits within 0.2 standardized units of 2017-March 2020 for 11 of the 14 markers; calcium (0.32), carbon dioxide (0.38) and sodium (0.47) differ more and should be checked before 2021-2023 is adopted. The between-cycle shifts are a separate harmonization question (`cycle_mean_shift_sd_units.csv`).

## 3. Demographic linkage

All 73,478 participants link to demographics (SEX, AGE, PREGNANT) read directly from the CDC DEMO files. Sex, age, pregnancy and all marker values are identical to the 21 December table (0 mismatches). Pregnancy is coded from RIDEXPRG (1 = pregnant); RIDEXPRG is asked only of women of reproductive age, so "not pregnant" includes "not asked".

## 4. Dynamic reference population

`scripts/NHANES/reference_population.py` takes `ReferenceCriteria` (age range, sex, pregnancy include/exclude/only, conditions to exclude, policy for unknown condition status, cycles) and refits the means, standard deviations, covariance, its inverse, condition number, rank and the empirical distance percentiles of the selected population, with optional held-out calibration (fit 50%, P95 on 25%, exceedance on 25%). Estimators: empirical, Ledoit-Wolf, MCD. Each step of the selection is written to an audit table.

Health status: `nhanes_reference_builder.py` codes diabetes, hypertension, heart failure, coronary heart disease, angina, heart attack, stroke, cancer, liver condition, kidney disease and current smoking as yes / no / unknown from the DIQ, BPQ, MCQ, KIQ_U and SMQ files. These columns are now filled from the CDC files (counts in `nhanes_reference_build_audit.csv`). The disease questions other than diabetes and hypertension are asked from age 20, so younger participants stay "unknown". Kidney disease is "unknown" for 1999-2000, whose questionnaire uses a different item (KIQ020) that is not mapped here. `select_reference` warns when a listed condition is "unknown" for every candidate row, and the selection audit records how many "unknown" rows are kept.

Results (14 markers, empirical covariance, PR #9 phase profiles; 17-marker rows in `reference_population_summary.csv`):

| Reference | N | Condition number | P95 | Held-out exceedance (5 splits) | Bed rest above P95 | Inspiration4 above P95 |
|---|---:|---:|---:|---|---|---|
| R0 corrected loader, repository cycles, all ages | 60,882 | 10.86 | 5.495 | 4.6–5.0% | 2/9 | 0/8 |
| R1 all cycles, all ages | 73,478 | 10.79 | 5.505 | 4.7–5.6% | 1/9 | 0/8 |
| R2 adults 18–64, non-pregnant | 45,035 | 12.46 | 5.495 | 4.8–5.4% | 2/9 | 0/8 |
| R3 age 25+, non-pregnant | 51,315 | 11.04 | 5.558 | 4.7–5.2% | 1/9 | 0/8 |
| R4 age 25–55, non-pregnant | 28,169 | 14.05 | 5.469 | 4.2–5.3% | 2/9 | 0/8 |
| R5 men 18–64 | 22,169 | 10.12 | 5.507 | 4.7–5.8% | not scored | not scored |
| R6 women 18–64, non-pregnant | 22,866 | 11.41 | 5.536 | 4.9–5.7% | not scored | not scored |
| R7 adults 20+, non-pregnant, no reported condition | 26,846 | 12.07 | 5.251 | 4.2–5.7% | 2/9 | 0/8 |

The 17-marker reference with re-derived derived markers has rank 15/17 in every population (P95 5.50–5.76). R0 reproduces PR #9 exactly (condition number 10.86, P95 5.4954; C1G0002 Pre-BR at the 95.06th and C1G0003 Pre-BR at the 96.56th percentile). The only participant-phases near the threshold in any population are C1G0002 and C1G0003 Pre-BR (93rd–98th percentile). Sex-specific references are fitted but not scored, because the profiles carry no sex field yet.

R7 excludes diabetes, hypertension, heart failure, coronary heart disease, angina, heart attack, stroke, cancer, liver condition and kidney disease, and drops participants with any of these unknown. Smoking is not part of the definition. R0–R6 are unchanged from 21 December.

## 5. Do the markers move as expected in disease subgroups?

Question from Steve Blattnig, 22 December 2026. The R7 group (healthy) is compared with adults who report each condition, in the ten cycles where all ten conditions are known. Expected directions were fixed before the comparison was run. Shifts are in healthy-group SD units, adjusted for sex, age and cycle, unweighted, with 95% intervals clustered by survey PSU.

| Condition | N | Shifts with an expected direction |
|---|---:|---|
| Diabetes | 6,644 | glucose +2.42 |
| Kidney disease | 1,712 | creatinine +1.94, BUN +1.10, potassium +0.32, albumin −0.51, carbon dioxide −0.28 |
| Liver condition | 2,176 | AST +0.66, ALT +0.57, alkaline phosphatase +0.38, bilirubin +0.09, albumin −0.23 |
| Heart failure | 1,800 | creatinine +1.03, BUN +0.68, albumin −0.52, sodium −0.21 |

All 15 go in the expected direction and every interval excludes zero, although some shifts are very small. The groups overlap. Without participants who report diabetes, the directions hold and most shifts are smaller (`sensitivity_without_diabetes.csv`).

With a healthy reference, 5.1% of held-out healthy participants exceed P95, against 46.6% with diabetes, 49.2% with kidney disease, 41.9% with heart failure and 25.9% with a liver condition. The 14-marker distance responds to disease but does not identify which one. Within age and sex groups, its AUC compared with one relevant marker is 0.80 vs 0.82 (glucose, diabetes), 0.79 vs 0.77 (creatinine, kidney disease), 0.68 vs 0.64 (ALT, liver condition) and 0.76 vs 0.66 (BUN, heart failure). Outputs in `output/exploratory/nhanes_condition_check/`.

Limits: self-reported conditions, treated participants, glucose not restricted to fasting samples, no survey weights.

## Commands

```
python scripts/NHANES/fetch_nhanes_linkage_files.py --out data/raw/NHANES
python scripts/NHANES/nhanes_reference_builder.py --biopro-dir data/raw/NHANES/biopro_xpt \
    --demo-dir data/raw/NHANES/demo_xpt --questionnaire-dir data/raw/NHANES/questionnaire_xpt \
    --out output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz
python scripts/cross_dataset/run_reference_population_scenarios.py \
    --reference output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz \
    --profiles output/exploratory/bsa_sensitivity/sample_phase_profiles.csv \
    --out output/exploratory/reference_population
python scripts/validation/reconcile_nhanes_extraction.py --combined output/Workbooks/nhanes_biopro_all_cycles_combined.csv \
    --xpt-dir data/raw/NHANES/biopro_xpt --wf-dir <folder with the four workflow sources> --out output/exploratory/nhanes_reconciliation
python scripts/validation/check_condition_marker_directions.py \
    --reference output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz --out output/exploratory/nhanes_condition_check
python -m unittest discover -s tests -v
```

Environment: the 22 December rebuild, scenarios, condition check and the unit tests (16 after the additions below) were run in Python 3.12 with the versions pinned in the repository (NumPy 1.26.4, pandas 2.2.3, SciPy 1.14.1, scikit-learn 1.5.2). The reconciliation in sections 1 and 2 was run on 21 December in Python 3.13.

## Limits

Unweighted reference. The examination weights and the design variables SDMVPSU and SDMVSTRA are carried in the table for the BSA weighting check. WTMEC2YR is filled for every cycle except 2017-March 2020, whose weight is in WTMECPRP; the two are kept in separate columns because 2017-March 2020 covers 3.2 years instead of 2, so they must be rescaled before cycles are combined; RIDAGEYR is top-coded by NHANES; health status is self-reported; distances are descriptive deviations from a reference, not risk scores.
