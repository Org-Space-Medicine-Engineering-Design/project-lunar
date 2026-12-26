# 1999-2000 kidney disease from KIQ020, and healthy vs disease NHANES references

Exploratory / post-submission. Prepared by İdil Doğa Türkmen for the LUNAR M&M subgroup, 26 December 2026. Follows the review comments on PR #11 (23 December 2026) and Steve Blattnig's suggestion of 18 December 2026. Builds on PR #11 (corrected, linked NHANES reference) and the profile routes in PR #12. Not a subgroup decision.

## Questions

1. R7 (adults 20+, non-pregnant, no reported condition) drops participants whose condition status is unknown. Kidney disease was "unknown" for all of 1999-2000, so R7 had no 1999-2000 participants. Can 1999-2000 kidney disease be read from that cycle's own questionnaire?
2. How do the Bed Rest and Inspiration4 profiles compare with an age 25+ healthy reference and with age 25+ disease groups?

## Inputs

- Corrected NHANES reference from `scripts/NHANES/nhanes_reference_builder.py` (PR #11), 73,478 participants.
- CDC NHANES 1999-2000 kidney questionnaire `KIQ.xpt` (https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/1999/DataFiles/KIQ.xpt, SHA-256 `308f8ffe...d702a`, added to `linkage_files_SHA256.txt`). KIQ020 asks "Ever told you had weak/failing kidneys?", the same question and target (both sexes, 20 years and older) as KIQ022 in later cycles, with the same codes: 1 yes, 2 no, 7 refused, 9 don't know.
- Phase profiles in `output/exploratory/panel_14_vs_17/phase_profiles_two_bedrest_routes.csv` (PR #12): Bed Rest Flight Chemistry only, Bed Rest all panels pooled, and Inspiration4 CMP phase means. This file is added by PR #12; if this change is reviewed before PR #12, the file can be copied from there.

## Change

`load_conditions` now reads kidney disease from `KIQ.xpt` / KIQ020 for a cycle when that cycle has no `KIQ_U` file. Later cycles still use KIQ022. `fetch_nhanes_linkage_files.py` downloads `KIQ.xpt`. Nothing else in the linked table changes.

## Before and after the KIQ020 mapping

| | 1999-2000 rows | kidney yes | kidney no | kidney unknown | R7 N (1999-2000) | S1 age 25+ healthy N (1999-2000) | S2 age 25-55 healthy N (1999-2000) |
|---|---:|---:|---:|---:|---|---|---|
| Before | 6,229 | 0 | 0 | 6,229 | 26,846 (0) | 23,188 (0) | 17,700 (0) |
| After | 6,229 | 129 | 3,982 | 2,118 | 28,972 (2,126) | 25,043 (1,855) | 19,057 (1,357) |

Of the 2,118 unknown rows after mapping, 2,109 are under 20, where KIQ020 is not asked, and 9 are adults 20+ (7 "don't know", 2 missing or not in the file). The linked table keeps the same 73,478 SEQNs, and only `kidney_disease` changes, in 4,111 rows of 1999-2000. Marker values, demographics and the other conditions are identical.

## Healthy and disease references, 14 markers

Percentiles are positions in each reference's own distance distribution. "Before" is the table with 1999-2000 kidney disease reset to unknown.

| Reference | Kidney 1999-2000 | N | P95 | Bed Rest, Flight Chemistry only, above P95 | Bed Rest, all panels pooled, above P95 | Inspiration4 above P95 | C1G0002 / C1G0003 Pre-BR percentile, Flight Chemistry only | C1G0002 / C1G0003 Pre-BR percentile, pooled |
|---|---|---:|---:|---|---|---|---|---|
| R2 adults 18-64, non-pregnant | after | 45,035 | 5.495 | 2/9 | 1/9 | 0/8 | 95.3 / 97.0 | 94.0 / 95.1 |
| R7 adults 20+, non-pregnant, no reported condition | before | 26,846 | 5.251 | 2/9 | 2/9 | 0/8 | 97.4 / 97.9 | 96.9 / 96.5 |
| R7 | after | 28,972 | 5.249 | 2/9 | 2/9 | 0/8 | 97.3 / 97.8 | 96.7 / 96.3 |
| S1 age 25+, non-pregnant, no reported condition | before | 23,188 | 5.265 | 2/9 | 2/9 | 0/8 | 97.2 / 97.7 | 96.6 / 96.4 |
| S1 | after | 25,043 | 5.272 | 2/9 | 2/9 | 0/8 | 97.1 / 97.7 | 96.4 / 96.2 |
| S2 age 25-55, non-pregnant, no reported condition | before | 17,700 | 5.177 | 2/9 | 2/9 | 0/8 | 97.9 / 98.2 | 97.2 / 97.0 |
| S2 | after | 19,057 | 5.183 | 2/9 | 2/9 | 0/8 | 97.8 / 98.1 | 97.0 / 96.9 |
| D1 age 25+, non-pregnant, reports diabetes | after | 6,996 | 5.456 | 1/9 | 0/9 | 0/8 | 91.8 / 95.9 | 90.5 / 94.3 |
| D2 age 25+, non-pregnant, reports kidney disease | after | 1,801 | 5.763 | 0/9 | 0/9 | 0/8 | 88.7 / 93.0 | 87.3 / 90.1 |
| D3 age 25+, non-pregnant, reports liver condition | after | 2,269 | 5.639 | 1/9 | 0/9 | 0/8 | 92.9 / 95.4 | 90.3 / 93.3 |
| D4 age 25+, non-pregnant, reports heart failure | after | 1,916 | 5.645 | 0/9 | 0/9 | 0/8 | 91.3 / 94.0 | 91.3 / 92.7 |

Before the mapping, the kidney disease group (D2) had 1,677 participants and C1G0002 / C1G0003 Pre-BR were at the 88.5th / 93.4th percentile on the Flight Chemistry route. The other disease groups do not use kidney status and do not change.

## Effect on the PR #11 outputs

Because the linked table changes, the PR #11 outputs that use the condition columns were rerun:

- `reference_population/`: only the R7 rows change. R7 goes from 26,846 to 28,972 participants, condition number 12.07 to 11.98, P95 5.251 to 5.249 (14 markers, empirical). Bed Rest stays 2/9 and Inspiration4 0/8. R0 to R6 are unchanged.
- `nhanes_condition_check/`: 1999-2000 now has all ten conditions known, so it joins the comparison (adults 20+, non-pregnant: 51,802 to 55,682; healthy: 26,846 to 28,972). All 15 marker shifts with an expected direction still go that way, and every interval excludes zero. Above the healthy P95: 5.1% of held-out healthy, 46.5% diabetes, 47.9% kidney disease, 40.1% heart failure, 25.5% liver condition (before: 5.1%, 46.6%, 49.2%, 41.9%, 25.9%).

## Reading

- Mapping KIQ020 brings 1999-2000 back into R7 and the age 25+ and 25-55 healthy references. The Bed Rest counts above P95 stay at 2/9 on both routes, and Inspiration4 stays at 0/8. The two Pre-BR percentiles move by at most 0.2 points.
- Against the healthy references (R7, S1, S2), C1G0002 and C1G0003 Pre-BR are at the 96th to 98th percentile on both Bed Rest routes. Against the age 25+ disease groups they are lower, mostly between the 87th and 96th percentile, but still well above the middle of those groups.
- Bed Rest above P95 is 2/9 on both routes for every healthy reference that excludes reported conditions, while R2 has 1/9 on the pooled route. The healthy filter matters more here than the Bed Rest route.

Limits: self-reported conditions; disease groups overlap; unweighted references; three Bed Rest participants and four Inspiration4 crew members; distances are descriptive deviations from a reference, not risk scores.

## Commands

```
python scripts/NHANES/fetch_nhanes_linkage_files.py --out data/raw/NHANES
python scripts/NHANES/nhanes_reference_builder.py --biopro-dir data/raw/NHANES/biopro_xpt \
    --demo-dir data/raw/NHANES/demo_xpt --questionnaire-dir data/raw/NHANES/questionnaire_xpt \
    --out output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz
python -B scripts/cross_dataset/run_healthy_vs_disease_reference.py \
    --reference output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz \
    --profiles output/exploratory/panel_14_vs_17/phase_profiles_two_bedrest_routes.csv \
    --out output/exploratory/healthy_vs_disease_reference
python -B -m unittest discover -s tests -v
```

Environment: Python 3.12.10 with the versions pinned in `requirements.txt` (NumPy 1.26.4, pandas 2.2.3, SciPy 1.14.1, scikit-learn 1.5.2). No random resampling is used. All 23 unit tests pass (16 existing, 7 new).

## Outputs

- `output/exploratory/healthy_vs_disease_reference/kiq020_mapping_before_after.csv`
- `output/exploratory/healthy_vs_disease_reference/healthy_vs_disease_summary.csv`
- `output/exploratory/healthy_vs_disease_reference/profile_scores_healthy_vs_disease.csv`
- Rebuilt `output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz` and `nhanes_reference_build_audit.csv`

## Related decisions

Which NHANES reference population is primary is open for the January M&M discussion (`docs/data-decisions.md` has no entry yet). This record does not propose a decision.

Reruns of the PR #11 outputs:

```
python scripts/cross_dataset/run_reference_population_scenarios.py \
    --reference output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz \
    --profiles output/exploratory/bsa_sensitivity/sample_phase_profiles.csv \
    --out output/exploratory/reference_population
python scripts/validation/check_condition_marker_directions.py \
    --reference output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz --out output/exploratory/nhanes_condition_check
```
