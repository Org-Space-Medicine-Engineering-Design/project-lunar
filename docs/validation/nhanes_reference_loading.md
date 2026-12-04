# Validation record: NHANES reference loading fix

Branch: `fix/nhanes-reference-loading`. Comparator: release tag `hrp-data-challenge-v1.0.0`.
Workstream: Data Extraction and Integration, with Methods Validation.
Status: draft. It should not be merged on its own (see "Dependency").

## What changes

`scripts/NHANES/nhanes_reference_rows.py` selects the NHANES rows used as the reference. Both Mahalanobis scripts (`lunar_full_reference_mahalanobis.py` and `mahalanobis_nhanes_i4_br.py`) call it right after reading `nhanes_biopro_all_cycles_combined.csv`. Units, markers, transformations, ridge and inverse are unchanged.

| Issue in the submitted loader | Evidence in the committed CSV | Change |
|:--|:--|:--|
| 2001-2002 stores ALP, total bilirubin and creatinine as `LBDSAPSI`, `LBDSTB`, `LBDSCR`; the loader reads only `LBXS*`, so those markers are empty for the cycle | 0 non-missing `LBXSAPSI`/`LBXSTB`/`LBXSCR` in `L40_B.xpt` rows; 6,891 / 6,890 / 6,891 under the `LBDS*` names, same units (medians 74 U/L, 0.7 mg/dL, 0.8 mg/dL vs 73, 0.7, 0.8 in 2003-2004) | read the `LBDS*` names when `LBXS*` is missing |
| The 2001-2002 second-exam file is a repeat draw; `groupby(SEQN).first()` fills empty first-exam markers from the second exam | 546 second-exam rows; 462 of the 536 retained 2001-2002 participants end up with a BUN/Cr ratio that is not their own BUN/Cr | first-exam rows only |
| 2017-2018 participants are re-issued under new SEQNs in the 2017-March 2020 pre-pandemic file | all 5,881 complete-case `BIOPRO_J` profiles (14 measured markers) appear exactly in `P_BIOPRO`; control 2015-2016 vs `P_BIOPRO`: 0 matches | 2017-2018 rows excluded (the participants stay in via `P_BIOPRO`) |

Reference N: 60,418 → 60,881 (2001-2002: 536 → 6,880; 2017-2018: 5,881 → 0, counted once in 2017-March 2020).

## Reproduction of the tag

At the tag, on the committed inputs, both scripts reproduce the committed outputs:
`LUNAR_Mahalanobis_Full_NHANES_Reference.xlsx` (Subject_Distances, max |diff| 2.5e-12) and `mahalanobis_distance_summary.xlsx` (Summary_By_Phase, 1,000 iterations, seed 42, max |diff| 1.9e-12).

## Dependency: this fix exposes an exact singularity in the 17-marker covariance

In the 17-marker panel, log(BUN/Cr) = log BUN − log Cr in every NHANES row, and GLOBULIN = TP − ALB in nearly every row. At the tag, the only rows that broke the BUN/Cr identity were the 462 mixed 2001-2002 participants. Removing that error makes the covariance exactly singular in the BUN/Cr direction (that eigenvalue goes from 1.6e-3 to 0; `covariance_conditioning.csv`). With the scripts' 1e-6 ridge, that direction is then weighted by about 10^6, and any cohort whose BUN/Cr ratio is not exactly its BUN/Cr (Inspiration4 reports the lab ratio at some timepoints; phase means of a ratio are not the ratio of phase means) gets a very large distance.

Phase medians (`output/validation/nhanes_reference_loading/`):

| Phase | tag, 17 | fix, 17 | tag, 17 ratios re-derived | fix, 17 ratios re-derived | tag, 14 measured | fix, 14 measured |
|:--|--:|--:|--:|--:|--:|--:|
| I4 Preflight | 4.97 | 112.85 | 3.31 | 3.29 | 3.24 | 3.23 |
| I4 Postflight | 5.12 | 140.32 | 3.35 | 3.32 | 3.29 | 3.27 |
| BR Pre-BR | 15.18 | 123.19 | 14.68 | 14.72 | 14.66 | 14.69 |
| BR In-BR | 13.78 | 13.83 | 11.76 | 11.80 | 11.74 | 11.78 |
| BR Post-BR | 12.77 | 12.88 | 12.62 | 12.64 | 12.59 | 12.60 |

On either well-posed basis (cohort ratios re-derived from components, or the 14 measured markers), the loading fix moves every subject-phase distance by at most 0.05. The large values in the "fix, 17" column come from the covariance, not from the reference rows. Bed-rest distances stay high in every column because bed-rest calcium is still loaded as in the submission (separate decision).

Proposal: merge this together with, or after, the derived-marker decision (re-derive the ratios in the cohorts, or use the 14 measured markers). Until then the committed outputs in `output/Workbooks` and `output/figures` are left unchanged.

## How to reproduce

```
python scripts/validation/compare_nhanes_reference_loading.py \
    --inputs output/Workbooks --outdir output/validation/nhanes_reference_loading
```

Run with Python 3.12.3, numpy 1.26.4, pandas 2.2.3, scipy 1.14.1 and again with Python 3.13, numpy 2.5.3, pandas 3.0.5 (max difference between the two runs 5e-9).

## Related, not changed here

- `mahalanobis_nhanes_i4_br.py` fails with numpy ≥ 2 (`np.where` mixing a string and `np.nan` in `load_i4`); the tag outputs reproduce with numpy 1.26.4. `requirements.txt` is unpinned.
- `lunar_full_reference_mahalanobis.py` writes its workbook with `artifact_tool`, which is not on PyPI; this branch adds an openpyxl fallback with the same sheets and values.
- `lunar_final18_statistical_comparison.py` reads the combined CSV row by row and has the same three loading issues. It also needs `statsmodels` and `xlsxwriter` (not in `requirements.txt`), and from the committed inputs it does not reproduce the committed `LUNAR_Final18_Statistical_Comparison_Workbook.xlsx` (bilirubin, CO2 and total protein are not mapped; Individual_ZScores has 496 vs 606 rows).
