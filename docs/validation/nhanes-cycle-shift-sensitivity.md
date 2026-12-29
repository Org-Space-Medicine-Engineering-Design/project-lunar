# NHANES cycle-shift and cycle-policy sensitivity

Exploratory / post-submission analysis for DEI and BSA discussion. This work does not change the production reference policy or the PR #11 files.

## Question and inputs

The analysis checks whether cycle-specific shifts are reduced by age/sex adjustment or NCHS duration-pooled weights, and measures how cycle inclusion changes the 14-marker empirical reference and crew-profile distances. It uses the PR #11 linked reference (`N = 73,478`; 11 cycles) and the direct 14-marker panel with the log transforms in `scripts/NHANES/reference_population.py`. No external data were downloaded and no values were imputed.

Age/sex-adjusted shifts come from unweighted OLS on each transformed and full-reference-standardized marker with AGE, AGE squared, SEX and cycle indicators; fitted cycle means are centered around their sample-size-weighted mean. NCHS-weighted shifts use cycle-specific MEC weights scaled by `2.0/T`, or `3.2/T` for 2017–March 2020 (`WTMECPRP`). Reference-policy and crew-score scenarios are unweighted empirical Mahalanobis references using the same pseudoinverse method as PR #11. R7 excludes 1999–2000 because kidney-disease status is unknown for that cycle on the PR #11 base.

Raw, age/sex-adjusted and NCHS-weighted cycle shifts are each centered around the mean of their own reference population (R1/R2/R7), on the full R1 SD scale.

The 26 participant-phase profiles comprise 8 Inspiration4 profiles and 9 profiles from each of two UTMB Bed Rest routes: Flight Chemistry with albumin from `MR010G_Campaign_1_Other.csv`, and pooled workbook v3 restricted to total calcium in `mg/dL`.

## 2021–2023 minus 2017–March 2020

Signed differences in cycle-specific shifts, in full-reference SD units, on R1 (all ages). Endpoint counts are 9,434 for 2017–March 2020 and 6,234 for 2021–2023. The earlier reference note reported magnitudes for the larger contrasts; the signed CO2 and sodium differences below are negative.

| Marker | Raw unweighted | Age/sex adjusted | NCHS weighted |
|---|---:|---:|---:|
| Albumin | +0.039 | +0.096 | −0.001 |
| Alkaline phosphatase | +0.141 | +0.185 | +0.203 |
| ALT | +0.009 | +0.020 | −0.003 |
| AST | +0.110 | +0.114 | +0.097 |
| Total bilirubin | +0.166 | +0.173 | +0.128 |
| Calcium | +0.325 | +0.349 | +0.303 |
| Carbon dioxide | −0.380 | −0.401 | −0.479 |
| Chloride | +0.006 | +0.019 | +0.060 |
| Creatinine | +0.028 | −0.007 | +0.034 |
| Glucose | +0.090 | +0.040 | +0.124 |
| Potassium | +0.011 | −0.003 | −0.046 |
| Total protein | −0.004 | +0.025 | +0.156 |
| Sodium | −0.472 | −0.476 | −0.431 |
| BUN | +0.037 | −0.031 | −0.067 |

Age/sex adjustment leaves the calcium, CO2 and sodium contrasts nearly unchanged. Duration-pooled weighting modestly attenuates calcium and sodium, while the CO2 contrast remains and is larger in magnitude. Thus these three shifts are not explained by age/sex composition or duration-pooled weighting alone. The residual is cycle-associated, not proof of an assay/platform effect: this comparison cannot separate laboratory changes from other cycle-specific factors or establish causation.

The same signed contrasts are similar in R2 and R7:

| Population | Marker | Raw unweighted | Age/sex adjusted | NCHS weighted |
|---|---|---:|---:|---:|
| R1 | Calcium | +0.325 | +0.349 | +0.303 |
| R1 | Carbon dioxide | −0.380 | −0.401 | −0.479 |
| R1 | Sodium | −0.472 | −0.476 | −0.431 |
| R2 | Calcium | +0.344 | +0.355 | +0.305 |
| R2 | Carbon dioxide | −0.426 | −0.429 | −0.520 |
| R2 | Sodium | −0.476 | −0.477 | −0.429 |
| R7 | Calcium | +0.368 | +0.389 | +0.326 |
| R7 | Carbon dioxide | −0.405 | −0.424 | −0.498 |
| R7 | Sodium | −0.446 | −0.458 | −0.405 |

The raw cycle-shift calculations reproduce `output/exploratory/nhanes_reference/cycle_mean_shift_sd_units.csv` on R1 to two decimal places. The largest between-cycle R² marker is total bilirubin in R1 (20.08%), R2 (21.56%) and R7 (22.33%). In R2 the next largest are chloride (13.38%), albumin (10.03%), total protein (7.04%) and CO2 (6.14%).

## Cycle-policy references

Each cell below reports `N / condition number / P95 / P99` and crew participant-phase counts above P95 in the order Bed Rest Flight Chemistry, Bed Rest pooled v3, Inspiration4. All policy scenarios are unweighted.

| Policy | R1 | R2 | R7 |
|---|---|---|---|
| All 11 cycles | 73,478 / 10.79 / 5.505 / 7.427; 1/9, 0/9, 0/8 | 45,035 / 12.46 / 5.495 / 7.519; 2/9, 1/9, 0/8 | 26,846 / 12.07 / 5.251 / 7.374; 2/9, 2/9, 0/8 |
| Drop 2021–2023 | 67,244 / 10.83 / 5.503 / 7.431; 1/9, 0/9, 0/8 | 41,272 / 12.50 / 5.482 / 7.559; 2/9, 1/9, 0/8 | 24,293 / 12.01 / 5.265 / 7.388; 2/9, 2/9, 0/8 |
| Drop 1999–2000 | 67,249 / 10.83 / 5.519 / 7.435; 2/9, 0/9, 0/8 | 41,766 / 12.48 / 5.501 / 7.519; 2/9, 1/9, 0/8 | 26,846 / 12.07 / 5.251 / 7.374; 2/9, 2/9, 0/8 |
| Drop both endpoints | 61,015 / 10.89 / 5.522 / 7.445; 2/9, 1/9, 0/8 | 38,003 / 12.52 / 5.484 / 7.568; 2/9, 1/9, 0/8 | 24,293 / 12.01 / 5.265 / 7.388; 2/9, 2/9, 0/8 |
| 1999–2016 | 57,810 / 10.74 / 5.517 / 7.502; 2/9, 1/9, 0/8 | 35,120 / 12.14 / 5.497 / 7.630; 2/9, 1/9, 0/8 | 20,559 / 11.91 / 5.296 / 7.520; 2/9, 2/9, 1/8 |
| 2017–2023 | 15,668 / 11.20 / 5.578 / 7.496; 2/9, 2/9, 0/8 | 9,915 / 12.96 / 5.583 / 7.480; 3/9, 2/9, 0/8 | 6,287 / 12.59 / 5.204 / 7.322; 3/9, 2/9, 0/8 |

The largest changes are in the two-cycle 2017–2023 reference; R2 P95 is 5.583 versus 5.495 for all cycles, while its covariance condition number rises from 12.46 to 12.96. Dropping 1999–2000 leaves R7 unchanged because R7 already excludes that cycle. Across the 11 R1 and 11 R2 leave-one-cycle-out fits, P95 ranges are 5.497–5.519 and 5.482–5.512, respectively; the largest absolute differences from the all-cycle P95 are 0.014 (R1) and 0.017 (R2). Median Pre-BR distances range 5.420–5.520 (Flight Chemistry) and 5.098–5.225 (pooled v3) for R1, and 5.508–5.603 and 5.241–5.363 for R2.

These are descriptive reference sensitivities, not diagnosis, risk scores, causal effects or predictions. In particular, they do not determine whether a particular cycle should be retained; that requires a recorded team decision.

## Outputs and verification

Outputs are in `output/exploratory/nhanes_cycle_shift_sensitivity/`: four CSVs (`cycle_shifts_raw_vs_adjusted.csv`, `delta_2021_2023_vs_2017_2020.csv`, `cycle_policy_reference_summary.csv`, `crew_scores_by_cycle_policy.csv`) and two figures (`figure1_nhanes_cycle_shift_heatmap.png`, `figure2_cycle_policy_crew_sensitivity.png`). The score CSV contains 468 rows (26 profiles × 6 policies × 3 reference populations); cycle summary includes the additional 22 R1/R2 leave-one-cycle-out fits.

Software: Python 3.12.10, NumPy 1.26.4, pandas 2.2.3, SciPy 1.14.1, scikit-learn 1.5.2, Matplotlib 3.9.2, openpyxl 3.1.5.

Commands:

```text
python -B scripts/cross_dataset/run_nhanes_cycle_shift_sensitivity.py
python -B -m unittest discover -s tests -v
git diff --check
```

The analysis asserts exact all-cycle R1/R2/R7 N and P95 agreement with PR #11, exact all-cycle Inspiration4 and Bed Rest Flight Chemistry profile-score agreement with PR #11, the R1 raw-shift benchmark to two decimals, LOCO/era sample-size conservation, and consistency of exceedance counts between the summary and profile-score tables.
