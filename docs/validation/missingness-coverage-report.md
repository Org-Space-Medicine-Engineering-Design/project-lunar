# Missingness & Coverage Report validation

## Question and scope

Before the January MnM meeting, what observed coverage, draw counts, BUN/creatinine ratio derivation, and analyte sources/units are available for the 17-marker LUNAR panel across UTMB Bed Rest Campaign 1, Inspiration4, and NHANES?

- Workstream: MnM missingness report; exploratory / post-submission.
- Base: `upstream/main` at `fb54a6b` (local `main` fast-forwarded from upstream before the analysis branch was created).
- Initial commit: `3e26ed8`.
- Draft pull request: [#10 — Missingness & Coverage Report](https://github.com/Org-Space-Medicine-Engineering-Design/project-lunar/pull/10).
- The report distinguishes the 14 directly measured markers from derived Globulin, A/G ratio, and BUN/Cr. It does not impute missing measurements.

## Inputs and software

The report reads, but does not modify:

- `output/Workbooks/Campaign1_Master_Long_REAL.xlsx` (`Master_Long`) for Bed Rest source-row provenance and observations.
- `data/raw/Inspiration4/LSDS-8_Comprehensive_Metabolic_Panel_CMP.upload_SUBMITTED.csv` for source CMP measurements, reported derived values, and units.
- `output/Workbooks/nhanes_biopro_all_cycles_combined.csv` for NHANES BIOPRO values and embedded `nhanes_cycle` / `source_file` provenance.

The NHANES XPT files in `data/raw/NHANES/biopro_xpt/` are Git LFS pointer files in this checkout; the report therefore uses the existing all-cycles combined CSV and does not claim to re-read the XPT payloads. The merged CSV has 73,170 rows, 72,624 unique `SEQN`, and source-file/cycle columns.

The code uses the repository's existing NHANES primary/second-exam fallback mapping for completeness and the NHANES loader's `groupby("SEQN").first()` ordering for the ratio audit. Bed Rest calcium counts preserve the raw source rows, exclude ICP `mmol/L` alternate-unit rows from total-calcium coverage, and keep ionized calcium separate. Duplicate source measurements on the same participant/date count as one dated observation in Table 2; the baseline row count remains visible. Derived values are calculated in memory only from paired, same-participant, same-date observations.

### NHANES scope and follow-up

This report intentionally audits the combined NHANES CSV and loader mapping currently committed on `main`. That keeps PR #10 independent of other in-flight changes on `upstream/main` and reproduces the pre-read v2 finding unchanged, including 462 `BUN/Cr` rows differing by more than 1% in cycle 2001–2002.

The 6.808% coverage reported for 2001–2002 ALP (`LBXSAPSI`), total bilirubin (`LBXSTB`), creatinine (`LBXSCR`), and `BUN/Cr` reflects legacy loader column mappings (`LBXS*` rather than `LBDSAPSI`, `LBDSTB`, and `LBDSCR`, respectively). These mappings were corrected in PR #2 and PR #11; the low coverage is not evidence that the laboratory measurements themselves are missing. The combined CSV currently on `main` also retains 2017–2018 (`BIOPRO_J`) and does not yet include 2007–2008 or 2021–2023.

After PR #11 is merged, NHANES coverage will be rerun against its corrected data as a follow-up; this PR preserves the existing `main`-based audit and its reproducible 462-row discrepancy result.

The figure design uses the Matplotlib object-oriented API, an Okabe-Ito qualitative palette and a sequential viridis heatmap, zero-based percentage/count axes where appropriate, despined axes, labeled units/counts, and an explicit `Exploratory / post-submission` note. Figure guidance was informed by:

Kassis, T., Agarwal, V., He, Y., Patel, D., & Brueckner, A. M. (2026). *Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents*. arXiv:2609.00065, v2. https://doi.org/10.48550/arXiv.2609.00065

Runtime used for this validation: Python 3.12.10, pandas 2.2.3, NumPy 1.26.4, Matplotlib 3.9.2, and openpyxl 3.1.5, matching the pinned versions in `requirements.txt`. No dependency manifest was changed.

## Commands and settings

Run from the repository root:

```powershell
python -B scripts/cross_dataset/build_missingness_coverage_report.py
git diff --check
```

No random sampling or imputation is used. Percentages use observed values divided by expected measurements/timepoints as described in each table. NHANES BUN/Cr discrepancy is relative absolute difference greater than 1% between the rowwise ratio carried through the per-`SEQN` first-nonmissing collapse and the ratio recomputed from the collapsed BUN and creatinine fields.

## Before-and-after and observed results

No baseline comparison output is overwritten or regenerated. The comparison is an audit of current source/loader behavior; the new outputs are written only under `output/exploratory/missingness_report/`.

The pre-read v2 claim is reproduced by the current loader logic: 462 of 60,418 complete-case NHANES profiles have a greater-than-1% BUN/Cr ratio difference after per-`SEQN` first-nonmissing collapse. All 462 are assigned to the 2001–2002 cycle, which has 536 complete-case profiles and includes main and second-exam rows in the combined file. Across the 170 cycle-by-analyte rows, NHANES observed-value coverage ranges from 6.808% to 93.896%. This is an alignment/aggregation audit finding, not evidence that a source value is clinically wrong.

In the current Inspiration4 raw CMP, all 28 participant-timepoint records have both BUN and creatinine, but only 6 source-reported BUN/creatinine ratio values are nonmissing; 5 of those 6 differ by more than 1% from the ratio calculated from same-timepoint components. The report retains the source-reported values and records the component-derived availability separately.

All 9 Bed Rest and 8 Inspiration4 participant-phase profiles have at least one observation for each of the 17 markers; this phase-level presence measure is not draw-level completeness. For each Bed Rest participant, CO2 has 1 of 2 expected phase dates in Pre-BR, 1 of 4 in-BR dates, and 2 of 2 post-BR dates. The raw Inspiration4 CMP records CO2 in mmol/L, while `output/Workbooks/Inspiration4_Master_Wide.csv` retains the value without unit metadata.

Outputs:

- `output/exploratory/missingness_report/table1_coverage_by_participant_phase.csv`
- `output/exploratory/missingness_report/table2_draws_per_phase.csv`
- `output/exploratory/missingness_report/table3_bun_creatinine_ratio_audit.csv`
- `output/exploratory/missingness_report/table3b_bun_creatinine_mismatches_and_crew_rows.csv`
- `output/exploratory/missingness_report/table4_sources_and_units_per_analyte.csv`
- `output/exploratory/missingness_report/figure1_draws_by_subject_phase.png`
- `output/exploratory/missingness_report/figure2_coverage_summary.png`

## Expected results, limitations, and unresolved items

- Table 1 contains all 9 Bed Rest and 8 Inspiration4 participant-phase profiles and NHANES coverage for each panel analyte in each available cycle; phase-level coverage must not be interpreted as completeness at every draw.
- Table 2 reports source-row counts separately from unique dated observations/timepoints; Bed Rest total-calcium treatment is explicitly identified.
- Table 3 summarizes row counts, reported and derivable ratios, >1% mismatches, and min/median/max percent differences by dataset, cycle, and audit status. Table 3b contains all Bed Rest and Inspiration4 audit rows plus exactly the 462 mismatching NHANES `SEQN` rows.
- Table 4 inventories source variable labels and recorded units, including repeated Bed Rest sources, excluded urine/ionized/alternate-unit values, and source-calculated NHANES/I4 fields.
- The user should inspect the generated figures and counts before commit. No before-and-after change to baseline files is expected; no tolerance is applicable to these descriptive counts.
- The pre-read's 462 finding depends on the NHANES first-nonmissing aggregation and should remain visible for the PR #2 review. No new data-policy decision is made here; see `../data-decisions.md`.
