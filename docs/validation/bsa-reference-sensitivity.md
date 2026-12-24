# BSA reference sensitivity and within-person validation

## Question and scope

Can the public NHANES reference, covariance estimator, 14- versus 17-variable panel, and within-person repeat-pair layer be independently checked using only files already present in the repository?

- Workstream: BSA subgroup; exploratory / post-submission.
- Pull request: [#9 — BSA reference sensitivity checks](https://github.com/Org-Space-Medicine-Engineering-Design/project-lunar/pull/9).
- Baseline: `upstream/main`, commit `fb54a6be7e38b8f2374b4c71cfd008ce8259bdd6`.
- Existing branch commits: `85b6335`, `6e503f8`.
- Frozen tag `hrp-data-challenge-v1.0.0` and baseline `output/Workbooks/` files were not changed.

## Inputs and assumptions

The analysis uses only repository files:

- NHANES cycles and repeated-exam fields: `output/Workbooks/nhanes_biopro_all_cycles_combined.csv`.
- Inspiration4 profiles: `output/Workbooks/Inspiration4_Master_Wide.csv`.
- Bed Rest profiles: `data/raw/BR_UTMB/Campaign01/CRF/MR010G_Campaign_1_Flight_Chem_Profile.csv` and `MR010G_Campaign_1_Other.csv`.
- Within-person repeat pairs: first- and second-exam fields (`LB2*`) already represented in the combined NHANES workbook.

The reference includes `main` and `main_pre_pandemic` exams; `second_exam` rows are excluded from the cross-sectional reference and used only for repeat-pair checks. The duplicate-adjusted reference drops `BIOPRO_J.xpt` (2017–2018) while retaining `P_BIOPRO.xpt` (2017–March 2020). The 14-variable panel contains direct measurements; the 17-variable comparator adds Globulin, albumin/globulin ratio, and BUN/creatinine ratio. Repository transformations are retained. Missing measurements are not imputed; each analysis uses complete cases for its panel.

Bed Rest calcium is taken only from the total-calcium `mg/dL` field in the Flight Chemistry file; ionized calcium and alternate-unit calcium fields are not averaged into it. No data were downloaded or altered.

## Software and reproducibility

- Python 3.12.10; NumPy 1.26.4; pandas 2.2.3; SciPy 1.14.1; scikit-learn 1.5.2; Matplotlib 3.9.2.
- Command: `python -B scripts/cross_dataset/run_bsa_reference_sensitivity.py`
- Random seed: 42. Bootstrap iterations: 1,000. `MinCovDet` uses `random_state=42`, both its default support fraction and `support_fraction=0.9`.
- The script completed successfully. It writes labeled CSV and PNG outputs to `output/exploratory/bsa_sensitivity/`; all figures include axis labels, units and relevant sample counts, plus the label “Exploratory / post-submission”.

## Before-and-after and observed results

This is a post-submission sensitivity analysis rather than a code-for-code comparison to the frozen submission. Omar's methods-review slides (slides 11–14) are the comparison reference; cohort filters differ where demographic files are unavailable.

### NHANES reference and cycles

- The combined workbook contains 72,624 `main` / `main_pre_pandemic` rows. The primary duplicate-adjusted reference has 60,882 complete rows for each panel; the all-main-cycle comparison has 66,763.
- The 2001–2002 main file has 7,445 rows. The second-exam file has 546 rows and all 546 `SEQN` identifiers match first-exam records. The first- and second-exam fields include historical names (`LBDSAPSI`, `LBDSTB`, `LBDSCR`) and `LB2*` fields. The complete 14-marker repeat-pair set is 536.
- The 2017–2018 and 2017–March 2020 files contain 5,881 exact matching complete 14-marker vectors despite having zero overlapping `SEQN` identifiers. The primary reference therefore excludes `BIOPRO_J.xpt` to avoid counting the reissued measurements twice.
- On the duplicate-adjusted reference, the 14-variable covariance condition number is 10.86 and its smallest eigenvalue is 0.2206, consistent with the slide values of approximately 11 and 0.22. The all-main-cycle values are 10.95 and 0.2180.
- The 17-variable covariance is rank 15/17 because `Globulin = Total Protein - Albumin` and `log(BUN/Creatinine) = log(BUN) - log(Creatinine)` impose two exact linear dependencies that remain after standardization. Its smallest eigenvalue is -1.25e-15 (numerical zero) and condition number 5.82e15. This does not reproduce the slide's reported 2,100 and 0.0013; distances for this nearly singular panel are diagnostics, not a stable substitute for the 14-variable result.
- Across leave-one-cycle-out fits, participant-phase median distances range from 3.271 to 3.315 and P95 from 5.515 to 5.654 for 14 variables. For 17 variables, the corresponding ranges are 3.327–3.396 and 5.530–5.671.

### Classical, robust covariance, and bootstrap

- For the 14-variable reference, classical NHANES distance median/P95/P99 are 3.388/5.495/7.425. The P95 is close to the slide's 5.49; the comparison is approximate because this run uses 60,882 complete cases rather than the slide's demographically filtered reference.
- The 14-variable MCD reference P95 is 6.925 with default support and 6.746 with support fraction 0.9; the latter is close to the slide's 6.77.
- The 17-variable MCD fits emit 258 warnings with default support and 323 with support fraction 0.9, including rank-deficiency warnings. Their distances and reference quantiles are reported for transparency but should not be interpreted as robust estimates from a well-conditioned covariance.
- The fixed-seed, 1,000-resample bootstrap reports a percentile interval for every participant-phase profile in both panels. For the 14-variable panel, the median profile-level intervals are 5.471–5.540 (Bed Rest pre), 3.127–3.174 (Bed Rest post), 3.202–3.252 (Inspiration4 preflight), and 3.240–3.291 (Inspiration4 postflight).

### Within-person layer and calcium

- The 536 complete 14-marker repeat pairs yield a null-distance median of 3.076 and P95 of 5.345. The slides report 457 or 419 pairs and P95 values of 5.51 or 5.46 after demographic filtering; these are not the same cohort.
- `RIDAGEYR` and `RIDEXPRG` are absent from both workbook inputs. `DEMO_B.xpt` is absent, while `P_DEMO.xpt`, `L40_B.xpt`, and `L40_2_B.xpt` are Git LFS pointer files rather than locally available data. The available repeat-pair analysis is therefore unfiltered by age or pregnancy and cannot reproduce the slide's demographic exclusions.
- Bed Rest profiles use total calcium only, in `mg/dL`, from the Flight Chemistry source. No mixed-unit calcium values are present in the generated profiles.

## Outputs and unresolved issues

All generated tables and figures are under `output/exploratory/bsa_sensitivity/`, including cycle and duplicate audits, covariance conditioning, classical/MCD comparisons and fit warnings, LOCO sensitivity, bootstrap intervals and iterations, input-join audit, and the within-person repeat-pair results.

The shared `output/exploratory/bsa_sensitivity/sample_phase_profiles.csv` retained its committed schema and values in the pinned-environment rerun; Draft PRs #11 and #12 depend on this file.

The principal unresolved limitation is the rank-deficient 17-variable panel. The repeat-pair analysis also lacks demographic fields needed to reproduce the age/pregnancy-filtered slide cohort. No imputation, external download, clinical interpretation, or replacement of baseline results was performed.

## Related data decisions

Not applicable: no curated data, data-source decision, or baseline output was changed. The calcium source is explicitly restricted to total calcium in `mg/dL` for this exploratory analysis.
