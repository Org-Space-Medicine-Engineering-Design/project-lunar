# Validation record: Bed Rest CO2 comparability

## Question and baseline

Assess whether the UTMB Bed Rest Campaign 1 (2004) CO2 measurements are numerically comparable with NHANES and Inspiration4, and quantify how retaining or excluding CO2 changes NHANES-referenced Mahalanobis distance.

- Workstream: DEI subgroup; exploratory / post-submission.
- Baseline: `upstream/main` at `fb54a6be7e38b8f2374b4c71cfd008ce8259bdd6`.
- Initial commit: `64b4560`.
- Draft pull request: [#8 — Bed Rest CO2 comparability](https://github.com/Org-Space-Medicine-Engineering-Design/project-lunar/pull/8).

## Inputs and settings

- NHANES: `output/Workbooks/nhanes_biopro_all_cycles_combined.csv`; cycle and source-file provenance retained. Main CO2 is `LBXSC3SI`; the repeat-exam CO2 column `LB2SC3SI` is summarized separately.
- Bed Rest: `data/raw/BR_UTMB/Campaign01/CRF/MR010G_Campaign_1_Flight_Chem_Profile.csv` for raw CO2 and for reconstructing total calcium in mg/dL; `output/Workbooks/LUNAR_BedRest_Campaign1_OVERLAP_Summary_v3.xlsx` supplies the other overlap measures.
- Inspiration4: `output/Workbooks/LUNAR_Inspiration4_OVERLAP_Summary_v1.xlsx`, `Overlap_Data` sheet. `Inspiration4_Master_Long.csv` is a variable-name inventory in this checkout, not a subject-by-timepoint data table.
- The baseline Bed Rest workbook is read-only in this analysis. All of its calcium rows are replaced in memory by the raw Flight Chemistry `Calcium mg/dL` rows before phase aggregation. No file in `data/raw/` or baseline `output/Workbooks/` is modified.
- The 17-marker panel is the repository's locked panel: 14 non-derived measures plus globulin, albumin/globulin ratio, and BUN/creatinine ratio. The direct-only panel excludes those three derived variables.
- Measurements are averaged only within the documented participant-phase/timepoint groupings. Missing measurements are not imputed. Derived ratios are calculated from their component measurements when absent, following the existing overlap definitions.
- The NHANES reference uses first non-null values per `SEQN`, complete cases per analyzed marker set, the existing log transforms for skewed markers, sample SDs, and a `1e-6` covariance ridge with a symmetric pseudo-inverse. No bootstrap or random sampling is used.
- Reproduction command: `python -B scripts/cross_dataset/analyze_bedrest_co2_comparability.py`
- Runtime used here: Python 3.12.10, NumPy 1.26.4, pandas 2.2.3, SciPy 1.14.1, Matplotlib 3.9.2, and openpyxl 3.1.5, matching the pinned versions in `requirements.txt`.

## Raw Bed Rest CO2 inventory

The source file has no `Accession Number` column. The `A` suffix is retained as a repeat-verification flag (as described on methods-review slide 15), not treated as an assay method. `H` and `L` are retained as value qualifiers.

| Subject_ID | Test_Phase | BR_Day | Date | Accession Number | Raw value | Flags | Unit |
|---|---|---:|---|---|---:|---|---|
| C1G0001 | PRE_TEST | 10 | 8/30/2004 | Not present | 29.6 | — | mmol/L |
| C1G0001 | IN_TEST | 28 | 10/6/2004 | Not present | 24.3 (L) | L | mmol/L |
| C1G0001 | POST_TEST | 0 | 11/8/2004 | Not present | 29.2 | — | mmol/L |
| C1G0001 | POST_TEST | 7 | 11/15/2004 | Not present | 27.9 | — | mmol/L |
| C1G0002 | PRE_TEST | 10 | 8/30/2004 | Not present | 32.2A (H) | A; H | mmol/L |
| C1G0002 | IN_TEST | 28 | 10/6/2004 | Not present | 28.8 | — | mmol/L |
| C1G0002 | POST_TEST | 0 | 11/8/2004 | Not present | 29 | — | mmol/L |
| C1G0002 | POST_TEST | 7 | 11/15/2004 | Not present | 23.7 (L) | L | mmol/L |
| C1G0003 | PRE_TEST | 10 | 8/30/2004 | Not present | 34.9A (H) | A; H | mmol/L |
| C1G0003 | IN_TEST | 28 | 10/6/2004 | Not present | 29.3 | — | mmol/L |
| C1G0003 | POST_TEST | 0 | 11/8/2004 | Not present | 27.9 | — | mmol/L |
| C1G0003 | POST_TEST | 7 | 11/15/2004 | Not present | 27.4 | — | mmol/L |

## Method and matrix comparability

- `docs/BedRest/README.md` identifies the Flight Chemistry overlap data and reports CO2 in mmol/L, but does not identify the analyzer, specimen matrix, or measurement method. Methods-review slide 15 also says those UTMB details are undocumented.
- The Inspiration4 overlap workbook maps CO2 to `CMP__CARBON DIOXIDE`; its `Units_Audit` says “See source CMP/Eve panel metadata.” The workbook does not establish a unit, analyzer, matrix, or method. The underlying source file, `data/raw/Inspiration4/LSDS-8_Comprehensive_Metabolic_Panel_CMP.upload_SUBMITTED.csv`, records CO2 in `mmol/L` (cross-checked in Draft PR #10), matching the calculation assumption used here.
- `docs/NHANES/README.md` describes BIOPRO as serum chemistry and identifies `LBXSC3SI` / mmol/L. It does not map analyzer/method by cycle. Slide 15 lists indirect ion-selective electrode for 2001–2016 and enzymatic methods for 2017–2023; this analysis treats that as a review-slide statement, not an independently verified cycle-to-file mapping.
- The combined input includes a separate `2017-March 2020` / `P_BIOPRO.xpt` provenance group in addition to the `2017-2018` file, although the README describes the reference as 1999–2018. Both groups are reported separately; the scope discrepancy is unresolved.
- Therefore, observed numeric similarity or difference does not establish assay equivalence. The slide's “day -10” description also differs in sign from raw `BR_Day=10`; confirm the sign convention with the source owner.

## Results and comparison

The script wrote all results under `output/exploratory/bedrest_co2_comparability/`.

- Raw Bed Rest CO2 inventory: 12 source rows; 3 participants; 1 pre, 1 in, and 2 post measurements per participant.
- Inspiration4 CO2 source inventory: 28 subject-timepoint rows from the overlap workbook; values range from 19 to 28. Its workbook does not specify the value unit.
- NHANES `LBXSC3SI` cycle means range from 23.475 mmol/L (2001–2002, n=6,891) to 25.541 mmol/L (2017–2018, n=5,901); SD range 2.095–2.482 mmol/L and P95 range 27–30 mmol/L. The separate 2001–2002 `LB2SC3SI` repeat-exam rows have n=544, mean 23.835, SD 2.540, median 24, and P95 28 mmol/L. Full per-cycle statistics are in `nhanes_co2_cycle_summary_exploratory_post_submission.csv`.
- The 17-marker complete-case NHANES reference has n=60,418, mean CO2 24.887 mmol/L, and SD 2.340 mmol/L. The 14-direct-marker reference has n=60,427. The 17-marker complete-case count differs from the 59,882 figure cited in some existing project materials; this analysis does not resolve that discrepancy.
- Complete-case NHANES reference counts when CO2 is retained/excluded are 60,418/60,419 for the 17-marker basis and 60,427/60,428 for the 14-marker direct-only basis.
- Bed Rest pre-phase CO2 z-scores in the 17-marker reference are +2.014 (C1G0001), +3.125 (C1G0002), and +4.279 (C1G0003). Their coordinate-wise CO2 terms are 27.1%, 12.6%, and 61.8% of D2, respectively. In the 14-marker direct-only analysis, those percentages are 52.9%, 60.7%, and 93.0%.
- Slide 15 displays 49%, 49%, and 90% for the three pre-BR participants. The panel and contribution formula are not specified there; these values are not directly reproducible from the slide. The current coordinate-wise results therefore do not establish or refute that slide calculation.
- Inspiration4 reported preflight CO2 phase means range from 21.333 to 25.000; postflight means range from 22.000 to 25.500. Its source workbook does not specify units, so these z-scores and D2 terms assume mmol/L without conversion and require source-metadata confirmation. Every participant-phase score and its unit-status note are in `co2_zscore_d2_contributions_exploratory_post_submission.csv`.
- Mahalanobis sensitivity medians (n=3 Bed Rest participants per phase; D is unitless):

| Panel basis | Phase | CO2 retained | CO2 excluded | Difference |
|---|---|---:|---:|---:|
| 17 markers (14 direct + 3 derived) | Pre-BR | 6.620 | 4.254 | +2.366 |
| 17 markers (14 direct + 3 derived) | In-BR | 8.213 | 7.898 | +0.315 |
| 17 markers (14 direct + 3 derived) | Post-BR | 4.006 | 3.886 | +0.120 |
| 14 direct-only markers | Pre-BR | 5.084 | 2.351 | +2.733 |
| 14 direct-only markers | In-BR | 2.822 | 2.822 | +0.000 |
| 14 direct-only markers | Post-BR | 3.043 | 2.656 | +0.388 |

CO2 inclusion/exclusion refits the covariance matrix for each corresponding marker set. The coordinate-wise CO2 D2 term is not a strictly additive “share”: covariance cross-terms can make it negative. All summaries are descriptive, not causal, diagnostic, or predictive.

The retained-versus-excluded comparison uses the same source workbooks, reconstructed calcium values, participant-phase profiles, and NHANES input. Each marker subset is standardized and fit on its own complete-case reference rows; NHANES reference counts are recorded per scenario in the long-form sensitivity CSV.

## Expected and observed checks

- Expected: preserve every raw CO2 row and flag, use no imputation, and keep new files separate from the frozen baseline. Observed: all 12 Bed Rest and 28 Inspiration4 CO2 source rows were preserved; no raw or baseline workbook was changed.
- Expected: produce participant-phase scores for Bed Rest and Inspiration4, and compare the four panel/CO2 combinations. Observed: 34 CO2 score rows, 68 sensitivity rows, and 12 Bed Rest phase summaries were generated; all target rows were complete after explicitly deriving the documented ratios from observed components.
- Expected: report NHANES cycle variability. Observed: 10 cycles with `LBXSC3SI` plus the 2001–2002 `LB2SC3SI` repeat-exam distribution were summarized.
- The pinned Python 3.12.10 rerun completed successfully; all output-shape assertions passed (12 Bed Rest raw rows, 28 Inspiration4 source rows, 11 cycle/source summaries, 34 CO2 score rows, 68 Mahalanobis rows, 12 phase summaries with n=3, six CSVs, and one PNG).
- Compared with the committed artifacts, all six CSVs retain the same table structure and values within floating-point precision; the maximum absolute numeric difference was `6.6e-11`, and all reported Mahalanobis sensitivity medians remain unchanged to three decimals. The regenerated PNG retains its 2700 × 1650 dimensions but differs at the pixel level, so the rerun image is retained.

## Outputs and related decisions

- `bedrest_co2_raw_source_records_exploratory_post_submission.csv`
- `inspiration4_co2_source_records_exploratory_post_submission.csv`
- `nhanes_co2_cycle_summary_exploratory_post_submission.csv`
- `co2_zscore_d2_contributions_exploratory_post_submission.csv`
- `mahalanobis_co2_sensitivity_long_exploratory_post_submission.csv`
- `mahalanobis_co2_sensitivity_phase_summary_exploratory_post_submission.csv`
- `bedrest_co2_mahalanobis_sensitivity_exploratory_post_submission.png`
- Related data decision: none filed. Assay/matrix comparability and NHANES cycle-method mapping remain open for subgroup review.
