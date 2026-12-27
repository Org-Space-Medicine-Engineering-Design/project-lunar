# NHANES survey-weighting and PSU-bootstrap sensitivity

## Question and scope

This exploratory / post-submission analysis tests how NHANES examination weights and a stratified PSU-cluster bootstrap affect the 14 directly measured marker reference and crew-profile Mahalanobis distances. It is stacked on Draft PR #11, based on `pr11-base` commit `9168ed6032e11eefb48267308914d1045267fe9e`. No PR #11 script, test, or output was modified.

- Proposed commit: `analysis: add BSA NHANES survey-weighting and PSU-bootstrap sensitivity`

The analysis compares unweighted estimates with NCHS duration-pooled and equal-cycle-weighted estimates for references R0-R7. Crew scoring includes eight Inspiration4 participant-phase profiles and two UTMB Bed Rest Campaign 1 routes (nine profiles each). Results are descriptive only and do not change the production source policy or constitute clinical, causal, or predictive conclusions.

## Inputs and settings

- Linked NHANES source: `output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz` from PR #11.
- Crew inputs: the repository's Inspiration4 overlap workbook, Bed Rest Campaign 1 raw CRF files, and Bed Rest pooled overlap workbook v3. The Flight Chemistry route takes albumin from the associated MR010G Other file because the Flight Chemistry profile does not contain albumin. The pooled workbook route's calcium rows are restricted to total calcium in `mg/dL`; ionized calcium and ICP `mmol/L` duplicates are excluded.
- Panel: the 14 direct markers in `scripts/NHANES/reference_population.py`; Globulin, A/G ratio, and BUN/Creatinine ratio are excluded.
- Reference definitions: R0-R7 in `scripts/cross_dataset/run_reference_population_scenarios.py`, including its cycle, age, sex, pregnancy, and condition filters. R5 and R6 are included as additional sex-specific checks.
- Transformations: the same marker-specific log transforms, sample SD, standardized empirical covariance, Moore-Penrose inverse, and empirical distance percentiles used by the PR #11 reference implementation for unweighted estimates. No imputation is used.
- Software: Python 3.12.10, NumPy 1.26.4, pandas 2.2.3, SciPy 1.14.1, scikit-learn 1.5.2, Matplotlib 3.9.2, openpyxl 3.1.5, and statsmodels 0.14.4.
- Weighting schemes:
  - `unweighted`: every complete-case reference row has weight 1.
  - `nchs_pooled`: `WTMEC2YR × (2.0 / T)` for 2-year cycles and `WTMECPRP × (3.2 / T)` for 2017-March 2020, where `T` is the sum of durations represented among complete-case rows with positive active weights for that reference.
  - `equal_cycle_weighted`: each cycle's positive examination weights are normalized to total `1 / n_cycles`.
- Weighted means and variances use the sum-of-weights divisor; the standardized weighted covariance is calculated on the resulting z-scores. Weighted P50/P95/P99 use the inverse weighted empirical CDF. Kish effective sample size is `(sum w)^2 / sum(w^2)`.
- Bootstrap: 1,000 iterations, seed 42. The design-aware method uses the Rao-Wu-Yue rescaled sub-bootstrap within cycle-specific `SDMVSTRA` strata: for `n_h >= 2`, sample `m_h = n_h - 1` PSUs with replacement and multiply each selected PSU's survey weights by `(n_h / (n_h - 1)) * counts_h`; singleton-PSU strata retain multiplier `1.0`. Replicates refit with NCHS-pooled weights. The comparator is a naive i.i.d. unweighted row bootstrap. Both methods are run for R2 and R7.
- Reproduction command: `python -B scripts/cross_dataset/run_bsa_survey_weighting_sensitivity.py`
- Unit-test command: `python -B -m unittest discover -s tests -v`

## Weight and design audit

The linked reference contains 73,478 rows across 11 cycles. Each cycle has 100% positive coverage for its active examination weight: `WTMEC2YR` for the 2-year cycles and `WTMECPRP` for 2017-March 2020. `SDMVSTRA` and `SDMVPSU` are positive and present for all rows. No complete-case reference rows were excluded for missing or nonpositive active weights. Cycle durations and separate missing/nonpositive counts for both weight fields and both design fields are recorded in `output/exploratory/bsa_weighting_sensitivity/weight_audit_by_cycle.csv`.

## Unweighted benchmark and observed results

The unweighted calculations match the committed PR #11 14-marker reference sample sizes and P95 values for R0, R1, R2, R3, R4, and R7. Directly assembled Inspiration4 and Flight Chemistry Bed Rest distances also match the PR #11 saved scores for each applicable profile and reference. The pooled Bed Rest route intentionally differs because it averages the broader workbook's source panel.

The table reports complete-case N, Kish `N_eff`, weighted covariance condition number, reference P95, and crew-profile exceedances in the order Flight Chemistry Bed Rest / pooled workbook v3 Bed Rest / Inspiration4. P95 and distances are dimensionless.

| Reference | Weighting | N | N_eff | Condition number | P95 | Exceedances (Flight Chem / pooled v3 / I4) |
|---|---|---:|---:|---:|---:|---:|
| R0 | unweighted | 60,882 | 60,882 | 10.859 | 5.495 | 2 / 0 / 0 |
| R0 | nchs_pooled | 60,882 | 31,310 | 10.781 | 5.518 | 2 / 1 / 0 |
| R0 | equal_cycle_weighted | 60,882 | 32,109 | 10.597 | 5.529 | 2 / 1 / 0 |
| R1 | unweighted | 73,478 | 73,478 | 10.791 | 5.505 | 1 / 0 / 0 |
| R1 | nchs_pooled | 73,478 | 39,092 | 10.759 | 5.528 | 2 / 1 / 0 |
| R1 | equal_cycle_weighted | 73,478 | 40,015 | 10.620 | 5.536 | 2 / 1 / 0 |
| R2 | unweighted | 45,035 | 45,035 | 12.462 | 5.495 | 2 / 1 / 0 |
| R2 | nchs_pooled | 45,035 | 25,795 | 12.216 | 5.450 | 2 / 1 / 0 |
| R2 | equal_cycle_weighted | 45,035 | 26,339 | 12.091 | 5.456 | 2 / 1 / 0 |
| R3 | unweighted | 51,315 | 51,315 | 11.043 | 5.558 | 1 / 0 / 0 |
| R3 | nchs_pooled | 51,315 | 28,994 | 10.937 | 5.520 | 2 / 1 / 0 |
| R3 | equal_cycle_weighted | 51,315 | 29,548 | 10.737 | 5.533 | 2 / 1 / 0 |
| R4 | unweighted | 28,169 | 28,169 | 14.046 | 5.469 | 2 / 1 / 0 |
| R4 | nchs_pooled | 28,169 | 17,407 | 13.421 | 5.454 | 2 / 1 / 0 |
| R4 | equal_cycle_weighted | 28,169 | 17,701 | 13.304 | 5.465 | 2 / 1 / 0 |
| R7 | unweighted | 26,846 | 26,846 | 12.073 | 5.251 | 2 / 2 / 0 |
| R7 | nchs_pooled | 26,846 | 16,101 | 11.867 | 5.230 | 2 / 2 / 0 |
| R7 | equal_cycle_weighted | 26,846 | 16,595 | 11.771 | 5.241 | 2 / 2 / 0 |

R5 and R6 results are available in `weighted_reference_summary.csv`. Their crew scores are exploratory cross-sex sensitivity checks, not sex-matched scoring, because the crew-profile table does not include a sex field. R0 represents 19.2 pooled years; R1-R6 represent 23.2 years. R7 represents 21.2 years because its specified unknown-condition policy drops 1999-2000.

## Bootstrap interval-width comparison

Entries are median 95% CI widths over 1,000 replicates. For Mahalanobis distance, the width is the median across all 26 crew profiles. The two methods use different estimators (NCHS-pooled weighted versus unweighted), so width comparisons describe this requested sensitivity and are not a like-for-like variance decomposition.

| Reference | Metric | Stratified PSU / NCHS pooled | Naive i.i.d. / unweighted |
|---|---|---:|---:|
| R2 | P95 | 0.084 | 0.059 |
| R2 | Condition number | 0.865 | 0.625 |
| R2 | Mahalanobis distance, median across profiles | 0.105 | 0.058 |
| R7 | P95 | 0.077 | 0.069 |
| R7 | Condition number | 0.954 | 0.781 |
| R7 | Mahalanobis distance, median across profiles | 0.120 | 0.080 |

Per-profile point estimates and intervals are in `output/exploratory/bsa_weighting_sensitivity/bootstrap_ci_psu_vs_iid.csv`.

## Outputs and validation

- `output/exploratory/bsa_weighting_sensitivity/weight_audit_by_cycle.csv`
- `output/exploratory/bsa_weighting_sensitivity/weighted_reference_summary.csv`
- `output/exploratory/bsa_weighting_sensitivity/crew_scores_weighted_vs_unweighted.csv`
- `output/exploratory/bsa_weighting_sensitivity/bootstrap_ci_psu_vs_iid.csv`
- `output/exploratory/bsa_weighting_sensitivity/figure1_weighting_reference_sensitivity.png`
- `output/exploratory/bsa_weighting_sensitivity/figure2_crew_distances_weighted_vs_unweighted.png`

The script asserts PR #11's unweighted sample sizes, P95 values, and saved participant-phase scores before creating the outputs. On the pinned environment, the script completed and the full suite passed **23/23 tests** (seven new BSA tests and all 16 existing PR #11 tests). `tests/test_bsa_survey_weighting.py` covers NCHS duration scaling and scale invariance, equal-cycle normalization, invalid-weight exclusion and counts, analytic weighted moments/quantiles/Kish N_eff, PR #11 P95 reproduction, Rao-Wu-Yue PSU rescaling, and fixed-seed PSU-bootstrap reproducibility.

## Limitations and data decisions

- The R7 definition drops unknown condition records. `kidney_disease` is unknown for all 1999-2000 records because `KIQ020` is not mapped on the PR #11 base; this excludes that cycle from R7. PR #14 addresses the mapping separately.
- The cluster bootstrap treats `(NHANES cycle, SDMVSTRA)` as a stratum and `SDMVPSU` as the within-stratum PSU key so recycled design codes from separate cycles are not merged.
- These are sensitivity estimates on public-proxy reference data, not a replacement for the agreed primary reference or for a final survey-analysis decision. No entry in `docs/data-decisions.md` was changed.
- Mahalanobis distances and exceedance counts are descriptive only; the small Bed Rest and Inspiration4 cohorts do not support clinical or causal interpretation.
