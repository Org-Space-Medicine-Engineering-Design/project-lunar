# PR #4 — Bed Rest calcium unit handling validation

## Question and scope

Does removing duplicate ICP calcium rows with paired units and keeping ionized calcium separate correct the Bed Rest calcium summaries, and how sensitive are results to using Flight Chemistry, ICP, or both? This is exploratory / post-submission work for DEI review, not a revision of the original Data Challenge results.

- Pull request: [#4 — Fix Bed Rest ICP calcium unit handling](https://github.com/Org-Space-Medicine-Engineering-Design/project-lunar/pull/4)
- Workstream: DEI — Data Extraction & Integration
- Baseline commit: `6b97543005250ee9ac48d9a44e86b58040349bb3` (merge commit for the frozen submission baseline).
- Upstream sync: `upstream/main` merged into `fix/bedrest-calcium-units` at `c4f9d60`; merge used `git merge`, not rebase.
- Proposed commit: not created; proposed message is `docs: add PR #4 validation record and calcium source policy comparison`.

## Inputs and assumptions

- UTMB Bed Rest Campaign 1 source files in `data/raw/BR_UTMB/Campaign01/CRF/`, specifically `MR010G_Campaign_1_Flight_Chem_Profile.csv`, `MR016G_Campaign_1_Nutritional_Status_Assessment_Bone_Marker_Panel.csv`, and source files needed for the unchanged analysis-panel variables.
- NHANES BIOPRO combined reference: `output/Workbooks/nhanes_biopro_all_cycles_combined.csv`; Inspiration4 overlap input: `output/Workbooks/LUNAR_Inspiration4_OVERLAP_Summary_v1.xlsx`.
- Existing pre-fix Bed Rest overlap workbook used only for the before/after calcium baseline: `output/Workbooks/LUNAR_BedRest_Campaign1_OVERLAP_Summary_v3.xlsx`. It was read, not modified.
- The source-policy variants use the same NHANES reference, Inspiration4 data, and non-calcium Bed Rest rows from the pre-fix baseline workbook. Corrected ionized-calcium rows from the rebuilt workbook are preserved separately and excluded from the 17-variable panel. Calcium is aggregated to one mean per subject-phase before phase summaries. There is no imputation.
- Variant A keeps Flight Chemistry and ICP total calcium after dropping an ICP `mmol/L` row only when the same subject/accession has the paired ICP `mg/dL` row. Variant B uses Flight Chemistry only. Variant C uses only ICP `mg/dL`. `PCBA-Ionized Calcium` remains separate from total calcium.
- Calcium z-scores use the Final 18 NHANES calcium mean and sample SD. Mahalanobis distances use the full-reference 17-variable method, including its log transforms and `1e-6` covariance ridge. Values are descriptive only.

## Software and commands

The analysis ran in the available `.venv`: Python 3.13.14, NumPy 2.5.5, pandas 3.1.2, SciPy 1.18.1, scikit-learn 1.9.1, openpyxl 3.1.5, and statsmodels 0.15.0. The repository requirements specify Python 3.12 and pinned versions; this environment does not match those pins, so validation in the pinned environment remains outstanding.

From the repository root with the project environment activated:

```powershell
python output/exploratory/bedrest_calcium_fix/compare_calcium_source_policies.py
python -m unittest discover -s tests -v
git diff --check
```

No random resampling is used in this comparison. The full-reference Mahalanobis calculation uses the method's fixed `1e-6` ridge; there is no bootstrap seed or iteration count to report.

## Before/after on the same reference inputs

Baseline values below reconstruct the pre-fix calcium aggregation from the existing workbook, where total calcium, ICP `mmol/L`, and ionized calcium were combined and treated as if they were one measure. The corrected column uses variant A. The NHANES reference, Inspiration4 workbook, and all non-calcium Bed Rest analysis variables are held constant. Baseline calcium mean and z-score are therefore intentionally labeled mixed-unit and are not physically interpretable as calcium concentrations.

| Phase | Baseline calcium mean (mixed units) | Corrected mean (mg/dL) | Baseline mean z (mixed units) | Corrected mean z | Baseline Mahalanobis median | Corrected Mahalanobis median |
|---|---:|---:|---:|---:|---:|---:|
| Pre-BR | 5.133 | 9.578 | -11.135 | 0.354 | 15.184 | 6.671 |
| In-BR | 5.904 | 9.767 | -9.140 | 0.843 | 13.779 | 8.332 |
| Post-BR | 5.519 | 9.456 | -10.137 | 0.038 | 12.774 | 3.987 |

## Flight Chemistry vs. ICP source-policy comparison

Each phase includes three complete subject-phase profiles. The source-measurement count differs by policy because Flight Chemistry and ICP do not have identical sampling schedules; observations are averaged within participant and phase before the phase mean is calculated.

| Option | Calcium source policy | Phase | Source measurements | Mean calcium (mg/dL) | Mean z-score | Mahalanobis median |
|---|---|---|---:|---:|---:|---:|
| A | Flight Chemistry + ICP (current PR policy) | Pre-BR | 9 | 9.578 | 0.354 | 6.671 |
| A | Flight Chemistry + ICP (current PR policy) | In-BR | 9 | 9.767 | 0.843 | 8.332 |
| A | Flight Chemistry + ICP (current PR policy) | Post-BR | 9 | 9.456 | 0.038 | 3.987 |
| B | Flight Chemistry only | Pre-BR | 3 | 9.400 | -0.105 | 6.621 |
| B | Flight Chemistry only | In-BR | 3 | 9.500 | 0.153 | 8.213 |
| B | Flight Chemistry only | Post-BR | 6 | 9.483 | 0.110 | 4.006 |
| C | ICP `mg/dL` only | Pre-BR | 6 | 9.667 | 0.584 | 6.770 |
| C | ICP `mg/dL` only | In-BR | 6 | 9.900 | 1.187 | 8.450 |
| C | ICP `mg/dL` only | Post-BR | 3 | 9.400 | -0.105 | 3.999 |

These are descriptive estimates from three participants, not an inferential basis for choosing a source policy. No Flight Chemistry vs. ICP decision is recorded here; the production behavior remains unchanged pending team discussion and an approved entry in `docs/data-decisions.md`.

## Expected and observed checks

- Raw ICP calcium contains 15 matched `mg/dL` / `mmol/L` pairs. The current builder drops the 15 duplicate ICP `mmol/L` records while retaining the 15 `mg/dL` values; unmatched `mmol/L` rows would remain eligible.
- Variant A retains 12 Flight Chemistry and 15 ICP `mg/dL` total-calcium source observations overall; variants B and C retain their respective sources only. All three variants produce three subject-phase calcium profiles in each phase.
- The comparison script writes `calcium_source_policy_comparison_exploratory_post_submission.csv` and `calcium_before_after_exploratory_post_submission.csv` next to itself. It writes no files under `output/Workbooks/` and does not modify `data/raw/`.
- A first comparison using the rebuilt workbook's non-calcium rows produced baseline Mahalanobis medians 15.135 / 13.835 / 12.881 and variant A medians 6.147 / 8.350 / 4.006. Comparing subject-phase summaries traced the input differences to ALT, AST, CHLORIDE, and CREATININE rows additionally present in baseline `MR016G_Campaign_1_Nutritional_Status_Assessment_Gen_Serum_Chemistry.csv`, and POTASSIUM and SODIUM rows additionally present in baseline `MR016G_Campaign_1_Nutritional_Status_Assessment_PCBA.csv`; the rebuilt overlap workbook uses Flight Chemistry only for these six variables. Re-running all options with baseline non-calcium rows yields baseline medians 15.184 / 13.779 / 12.774 and variant A 6.671 / 8.332 / 3.987, matching the baseline reference and Omar's slide 10 Pre-BR value (~6.67).
- The existing `output/exploratory/bedrest_calcium_fix/` overlap summary and Final 18 input remain the primary regenerated artifacts. Baseline workbooks and the frozen tag are untouched.
- Unit tests and `git diff --check` are run before handoff; results are reported with the review-ready branch status.

## Open points and data decisions

- The team must choose whether shared-date calcium should use A (both sources after duplicate removal), B (Flight Chemistry only), or C (ICP only). No official decision has been added to `docs/data-decisions.md`.
- The variants do not normalize for assay/platform differences or unequal collection cadence; each source measurement contributes to its subject-phase mean under the stated policy.
- Validation was run with the available Python 3.13.14 environment rather than the repository's Python 3.12 pinned environment.
