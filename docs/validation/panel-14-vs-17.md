# 14 measured markers (primary) vs 17 markers (sensitivity): comparison on a common reference

Exploratory / post-submission. Prepared by Omar Rafael Pérez Gallardo (OMROS LAB) for the LUNAR M&M subgroup vote in January 2027, 21 December 2026. Builds on the held-out checks by Lissandra Kruse Fuganti (15 Dec 2026), PR #9 by Minh Tran and the M&M decision tracker. Not a subgroup decision.

## Proposal under review

- Primary analysis: the 14 directly measured analytes.
- Sensitivity analysis: the 17-marker panel with GLOBULIN, A/G ratio and BUN/creatinine re-derived from the phase-mean components (scenario E2), reported against its own NHANES P95.
- The derived markers remain available for descriptive statistics (Jonathan Dowling's proposal).

## Inputs

Corrected NHANES reference from `scripts/NHANES/nhanes_reference_builder.py` (see `nhanes-reference-population.md`). Phase profiles in `output/exploratory/panel_14_vs_17/phase_profiles_two_bedrest_routes.csv`:
- Bed Rest, Flight Chemistry only, total calcium in mg/dL: PR #9 `sample_phase_profiles.csv`.
- Bed Rest, all chemistry panels of `LUNAR_BedRest_Campaign1_OVERLAP_Summary_v3.xlsx` pooled per phase, total calcium in mg/dL, ionized calcium excluded: OMROS LAB route of 11 Nov 2026.
- Inspiration4 CMP phase means: PR #9.

## Results

Conditioning (standardized reference covariance): 14 markers, condition number 10.1–14.0 across the seven reference populations in `reference_population_summary.csv`; 17 markers with re-derived derived markers, rank 15/17 in every population (exactly singular; pseudo-inverse).

| Reference | Panel | Bed Rest route | Bed Rest above own P95 | Inspiration4 above own P95 | Largest Bed Rest |
|---|---|---|---|---|---|
| Repository cycles, all ages (N 60,882) | 14 | Flight Chemistry only | 2/9 | 0/8 | C1G0003 Pre-BR, 96.6th pct |
| | 14 | all panels pooled | 0/9 | 0/8 | C1G0003 Pre-BR, 94.8th pct |
| | 17 (E2) | Flight Chemistry only | 1/9 | 0/8 | C1G0003 Pre-BR, 95.9th pct |
| | 17 (E2) | all panels pooled | 0/9 | 0/8 | C1G0003 Pre-BR, 93.9th pct |
| Adults 18–64, non-pregnant (N 45,035) | 14 | Flight Chemistry only | 2/9 | 0/8 | C1G0003 Pre-BR, 97.0th pct |
| | 14 | all panels pooled | 1/9 | 0/8 | C1G0003 Pre-BR, 95.1st pct |
| | 17 (E2) | Flight Chemistry only | 1/9 | 0/8 | C1G0003 Pre-BR, 96.3rd pct |
| | 17 (E2) | all panels pooled | 0/9 | 0/8 | C1G0003 Pre-BR, 94.3rd pct |

## What moves the threshold crossings

The two Bed Rest routes differ only in which chemistry panels feed each phase mean. For C1G0003 Pre-BR on the same 14-marker reference, D is 5.880 with Flight Chemistry only and 5.443 with the panels pooled. The largest differences are potassium (4.9 mmol/L in Flight Chemistry vs 4.15–4.3 in the Nutritional Status panels; z 2.57 vs 1.00), sodium, chloride and albumin. Carbon dioxide (34.9 mmol/L, z 4.4) is the largest standardized deviation in both routes. This explains the difference between the PR #9 profile (D 5.88) and the 15 Dec pre-read (D 5.46) that was open after the 17 Dec audit.

So for the two Pre-BR participant-phases near the threshold, the Bed Rest source policy (open in PR #4 and in DEI) moves the result more than the panel or the reference population does. The panel decision itself rests on conditioning: the 14-marker reference is well conditioned in every population tested, and the 17-marker reference is singular in every one.

## Commands

```
python scripts/cross_dataset/run_panel_14_vs_17_comparison.py \
    --reference output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz \
    --profiles output/exploratory/panel_14_vs_17/phase_profiles_two_bedrest_routes.csv \
    --out output/exploratory/panel_14_vs_17
```

## Dependencies

Uses the reference builder and selector from the NHANES reference PR. Bed Rest source policy: PR #4 and the DEI subgroup. NHANES loader fix in the existing scripts: PR #2. After the vote, the data-decisions log gets the agreed entry and the main scripts switch panel in a follow-up PR.
