# arn_gemelo_medula — BETA multi-mission radiobiological simulator (external contribution)

> **Epistemic status: BETA / proxy-based (v1.5.0).** This simulator is an independent, exploratory research tool. It is **not** an Artemis II prediction, **not** an official OSDR panel, **not** an AVATAR bone-marrow-chip panel or calibration, and **not** a calibrated digital twin. It is **not** part of the frozen `hrp-data-challenge-v1.0.0` submission record.

**Author:** José Ignacio García Ojeda (Independent Researcher, Actimbar SpA)
**Version / Status date:** `v1.5.0` · 29 December 2026
**Public beta viewer (English/Spanish toggle, English by default):** <https://garciaojedajoseignacio.github.io/project-lunar/>
**Public snapshot of the simulator (documentation, configuration, mission profiles and results; no source code):** <https://github.com/garciaojedajoseignacio/actimbar/tree/main/arn_gemelo_medula>

## Purpose

`arn_gemelo_medula` explores whether a small, deterministic, mechanistic model of hematopoietic-progenitor (CD34+) radiation damage and spaceflight physiology can reproduce post-flight systemic shifts observed in public Inspiration4 clinical data from OSDR (the same crew, and in part the same study, that LUNAR works with), while separating descriptive post-flight fit from untouched longitudinal out-of-sample holdout windows. It is shared here as a documented methods companion for LUNAR reviewers; the public snapshot linked above contains documentation, configuration, profiles and results, but not the simulator source code, so the runs cannot be re-executed from that link alone. It does not change any LUNAR data, script, output, or reference.

## Architecture (3 layers + 6 modules coupled through NF-κB; v1.5.0 parsimonious default)

| Layer | Role |
| --- | --- |
| **Layer 1 — Radiation environment** | Reads a mission profile (JSON; `LEO` for Inspiration4, `DEEP_SPACE` for an Artemis II forward-only software check) and computes time-resolved simple and complex DNA double-strand-break (DSB) production rates per CD34+ cell (GCR spectrum, geomagnetic cutoff, parameterized trapped protons in the South Atlantic Anomaly for LEO; lunar shielding and SPE events for deep space). |
| **Layer 2 — Damage/repair kinetics and six coupled pathways** | (0) DSB repair core (NHEJ + HR with Michaelis–Menten saturation, CD34+ cell cycle, Hill-type apoptosis branch); (1) glucocorticoids and lymphocyte redistribution; (2) mitochondrial ROS / 8-OHdG; (3) ATM/ATR–p53 signaling; (4) dsRNA sensors (PKR, RIG-I/MDA5, IRF3, OAS/RNase L); (5) plasma volume and erythropoiesis; (6) hepatorenal function. Modules 1–4 are coupled **non-linearly through a shared NF-κB node** (bilinear ROS×dsRNA synergy, Hill-type saturation, glucocorticoid-receptor transrepression). |
| **Layer 3 — Marker bridge, parsimonious profile, and provenance adapter** | Projects Layer 2 states onto 17 clinical output markers and wraps a frozen verification CLI so that simulated outputs are always labeled `SIMULACION_CAPA3`; labels such as `REAL_ARTEMIS_II` or `CHIP_AVATAR` are rejected. As of **v1.5.0**, the default publication profile is **`--mode parsimonious` (`k = 6` SVD-identifiable directions capturing 99.01% of Jacobian energy)** with the three remaining circular gains (`albumin_nfkb_slope`, `globulin_nfkb_slope`, `monocytes_gr_slope`) fixed at `0.0`. The full 87-parameter inventory (`--mode full`, `k = 82` free exploratory parameters) is retained solely under an explicit flag for historical reproducibility and audit. |

The model is designed for low-resource hardware (peak RSS `134.82 MB` in the full v1.5.0 test suite, under the 200 MB target; dependencies are limited to NumPy and SciPy for the model, plus pandas for building the proxy dataset).

## Data sources and provenance tags

- **Inspiration4 clinical proxy data (`VERIFIED_PUBLIC`):** Public OSDR files for crew `C001–C004` (N = 4), compared at post-flight windows (`R+1`, `R+45`, `R+82`, `R+194`) versus pre-flight (mean of `L-92`, `L-44`, and `L-3`) and harmonized independently by the simulator. `OSD-575` (`LSDS-8`), the same study used in LUNAR's Inspiration4 harmonization, provides the Comprehensive Metabolic Panel (clinical chemistry), CRP from the cardiovascular multiplex panel, and cytokines from the immune multiplex panel. `OSD-569` (`LSDS-7`, CBC/hematology) is an external simulator input and is not part of LUNAR's current harmonization.
- **Data-quality cleaning (`C003`, `L-92`, CBC):** The `OSD-569` CBC record for `C003` at `L-92` contains values outside the source file's own reference ranges (e.g., absolute neutrophils 10.1 cells/µL vs. 1500–7800; platelets 12.9 × 10³/µL vs. 140–400; absolute monocytes 1997 cells/µL vs. 200–950; absolute lymphocytes 6826 cells/µL vs. 850–3900). In v1.5.0, all longitudinal metrics exclude this single anomalous record from `C003`'s pre-flight CBC mean (mean of `L-44` and `L-3`; no value imputed or edited), which reverses the observed `R+1` group-mean direction for monocytes (`-3.02% → +6.65%`) and platelets (`+10.51% → -1.42%`).
- **Terrestrial reference:** NHANES 2021–2023, used when building the proxy dataset (reference statistics and z-scores). It does not enter the percent-change comparison. *Note:* this differs from the NHANES 1999–2018 reference used in the frozen Data Challenge baseline, and the reference-population question remains under discussion in LUNAR.
- **Reconstructed environment (not observed cabin dosimetry):** Inspiration4 orbit (~585 km, 51.6°, 71 h) reconstructed by Kepler + J2 propagation; trapped-proton dose parameterized (AE9/AP9-LEO style); solar activity from NOAA GOES-16 and Oulu (Φ = 322 MV); GCR from Badhwar–O'Neill 2014. Resulting simulated doses are unchanged in v1.5.0: **`1.873436 mGy`** for Inspiration4 and **`4.023043 mGy`** for the exploratory Artemis II forward-only run.
- **Literature-anchored CRP clearance (non-circular, `VERIFIED_PUBLIC`):** In v1.4.0/v1.5.0, the CRP post-flight clearance half-life was anchored directly to peer-reviewed human physiology (**`t1/2 = 19.0 h`**, Vigushin et al. 1993, DOI `10.1172/JCI116336`; confirmed by Pepys & Hirschfield 2003, DOI `10.1172/JCI18921`) without fitting against Inspiration4 `R+1` data.
- **Not used:** no AVATAR bone-marrow-chip data and no Artemis II biological data (neither is available). Individual ISS clinical panels remain tagged `CONTROLLED_ACCESS_PENDING`.

## Validation status (v1.5.0 — Inspiration4 proxy only)

Version 1.5.0 enforces a strict separation between **descriptive post-flight fit** (`R+1`, separating legacy misaligned splashdown `R+0` from temporally aligned `R+1`) and **untouched longitudinal predictive holdout** (`R+45`, `R+82`, `R+194`; 51 window-marker group means):

| Profile | Evaluation block | Temporal alignment label | RMSE (pp) | MAE (pp) | Bias (pp) | 95% CI coverage | Directional metric |
| --- | --- | --- | ---: | ---: | ---: | :---: | --- |
| **Parsimonious v1.5.0 (default, `k = 6`, 3 circular gains OFF)** | `DESCRIPTIVE_FIT` | `LEGACY (R+0 sim vs R+1 obs — misaligned)` | `5.1650` | `3.2048` | `+1.0709` | N/A | `11/17` agreement |
| **Parsimonious v1.5.0 (default, `k = 6`, 3 circular gains OFF)** | `DESCRIPTIVE_FIT` | `ALIGNED (R+1 sim vs R+1 obs)` | `11.2973` | `7.2022` | `-0.7797` | N/A | `10/17` agreement |
| **Parsimonious v1.5.0 (default, `k = 6`, 3 circular gains OFF)** | `PREDICTIVE_HOLDOUT` | `GLOBAL (R+45, R+82, R+194; 51 means)` | `19.2604` | `9.4330` | `+0.3444` | `44/51 (86.27%)` | `42/51` error |
| Full v1.5.0 (`--mode full`, `k = 82/87`, circular gains ON) | `DESCRIPTIVE_FIT` | `LEGACY (R+0 sim vs R+1 obs — misaligned)` | `5.3339` | `3.0335` | `+0.7344` | N/A | `14/17` agreement |
| Full v1.5.0 (`--mode full`, `k = 82/87`, circular gains ON) | `DESCRIPTIVE_FIT` | `ALIGNED (R+1 sim vs R+1 obs)` | `11.2996` | `7.2058` | `-0.7844` | N/A | `11/17` agreement |
| Full v1.5.0 (`--mode full`, `k = 82/87`, circular gains ON) | `PREDICTIVE_HOLDOUT` | `GLOBAL (R+45, R+82, R+194; 51 means)` | `19.2604` | `9.4330` | `+0.3444` | `44/51 (86.27%)` | `42/51` error |

Key findings from the v1.3.0 → v1.5.0 audit:

- **DSB/apoptosis core:** A DSB/apoptosis-only model shifts `0/17` markers at ~1.87 mGy in short LEO exposure, whereas high-dose OSDR *in vitro* datasets (`OSD-2, 152, 157, 410, 1012` at 1.50–2.50 Gy) exercise the DNA-repair/apoptosis core as expected (transcriptomic, not clinical validation).
- **Non-circular CRP anchor:** Anchoring CRP clearance to `t1/2 = 19.0 h` (Vigushin 1993) moved simulated `R+1` CRP from `+0.11%` to `+19.03%` (observed `+47.59%`) and reduced aligned `R+1` RMSE from `14.5710 pp` (v1.3.0) to `11.2973 pp` without altering the untouched holdout (`19.2604 pp`).
- **Evidence of parsimony:** Primary evidence comes from (1) Jacobian SVD (6 directions explain `99.01%` of energy; 69.5% of parameters are non-identifiable), (2) identical untouched holdout metrics to four decimal places (`19.2604 pp`, 95% CI coverage `44/51`), and (3) null circular-gain ablation (**`0.0000 pp`** holdout delta when turning off albumin, globulin, and monocytes). Information criteria on `n = 51` are reported only as secondary/orientative indicators (AICc for the full model is undefined because `k = 82 >= n - 1 = 50`).
- **Holdout breakdown and `R+194` diagnosis:** Per-window holdout RMSE is `11.3656 pp` at `R+45` (CI95 `16/17`), `10.3966 pp` at `R+82` (`15/17`), and `29.5909 pp` at `R+194` (`13/17`). Multiplex CRP alone accounts for **`91.8%`** of the `R+194` mean squared error (observed `+116.90%`, SD `153.32 pp`, range `-78%` to `+279%` across N = 4; sampling noise); excluding CRP, the remaining 16 markers yield RMSE `8.74 pp` at `R+194`.
- **Software checks:** **`46/46`** automated tests passing; peak RSS `134.82 MB`.
- **Artemis II run:** strictly a *forward-only software check* (`4.023043 mGy`) with no observed counterpart and zero calibration.

## Declared gaps (`MISSING_VERIFIED_SOURCE`) and limitations

1. **Post-cortisol bicompartmental glucose model (`MISSING_VERIFIED_SOURCE`):** Live peer-reviewed literature verification confirmed that human studies do not provide transferable constants for both compartments of a bicompartmental cortisol-induced insulin-resistance model. Krzyzanski et al. (2021, DOI `10.1007/s10928-021-09755-y`) model plasma glucose with a single compartment (`k_outG = 0.198 1/h`); Plat et al. (1996, DOI `10.1152/ajpendo.1996.270.1.E36`; 1999, DOI `10.1210/jcem.84.9.5978`) demonstrate 4–6 h latency and >16 h persistence without fitting biphasic washout constants; murine (Jin & Jusko 2013, DOI `10.1371/journal.pone.0081679`) and *in vitro* subcellular GR nuclear-export rates (DOI `10.1083/jcb.137.3.523`, `10.5599/admet.2414`) are non-transferable. Rather than inventing or fitting parameters against `R+1`, `tau_cortisol_h = 6.0 h` is left untouched (simulated `R+1` glucose `+0.63%` vs. `+24.06%` observed) and `--glucose-model bicompartmental` raises a typed `MissingVerifiedSourceError`. Multi-day post-flight lymphocyte decay also remains `MISSING_VERIFIED_SOURCE`.
2. **Pre-flight `NEUTROPHILS_ABS` and `AST` baselines (observational limitation only):** Possible pre-launch training-stress elevation in `L-92/L-44/L-3` (~3.4% residual of `R+194` MSE) was explicitly **not** adjusted or rescaled to avoid post-hoc circularity on `N = 4`.
3. **3D dosimetry and spacecraft shielding (`MISSING_VERIFIED_SOURCE`):** Orion 3D CAD shielding distribution, attitude quaternions, fine-step (`<= 60 s`) Van Allen AE9/AP9 transit profiles, voxelized bone-marrow phantom, and bulk ESA HREDA DOSTEL downloads remain typed stubs raising `MissingVerifiedSourceError`.
4. **Small cohort and unmodeled heterogeneity:** `N = 4` crew members exhibit wide inter-individual variability; the model produces one mean trajectory.
5. **Proxy ≠ AVATAR and panel mismatch:** The 17 peripheral-blood markers are **not** LUNAR's locked 17-variable chemistry panel (8 variables overlap: albumin, globulin, total protein, ALT, AST, ALP, creatinine, and glucose) and are not bone-marrow microfluidic-chip readouts.
6. **No extrapolation to Artemis II:** Three days in LEO (`1.873436 mGy`) do not represent HZE-dominated free-space exposure, a ~10-day lunar trajectory, or SPE risk. Outputs are descriptive and exploratory, not diagnostic or operational.

## Integrity and reproducibility

The frozen verification CLI (`src/arn_gemelo/cli.py`), pre-registered falsification criterion v1 (`criterio_falsacion_previo.md`), and archived draft v2 (`docs/criterio_falsacion_v2.md`) remain untouched and SHA-256 verified across all iterations through v1.5.0. Full architecture notes, hygienic comparison tables, and DOI traceability matrices are maintained in the simulator's public snapshot.

## Requested review

This is a documentation-only contribution. Reviewers are asked to check the accuracy of how LUNAR's data and harmonization are described here, and the clarity of the epistemic separation (BETA / proxy / not AVATAR / not Artemis II).
