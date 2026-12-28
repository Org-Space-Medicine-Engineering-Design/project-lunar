# arn_gemelo_medula — BETA multi-mission radiobiological simulator (external contribution)

> **Epistemic status: BETA / proxy-based.** This simulator is an independent, exploratory research tool. It is **not** an Artemis II prediction, **not** an official OSDR panel, **not** an AVATAR bone-marrow-chip panel or calibration, and **not** a calibrated digital twin. It is **not** part of the frozen `hrp-data-challenge-v1.0.0` submission record.

**Author:** José Ignacio García Ojeda (Independent Researcher, Actimbar SpA)
**Status date:** 28 December 2026
**Public beta viewer (English/Spanish toggle, English by default):** <https://garciaojedajoseignacio.github.io/project-lunar/>
**Public snapshot of the simulator (documentation, configuration, mission profiles and results; no source code):** <https://github.com/garciaojedajoseignacio/actimbar/tree/main/arn_gemelo_medula>

## Purpose

`arn_gemelo_medula` explores whether a small, deterministic, mechanistic model of hematopoietic-progenitor (CD34+) radiation damage and spaceflight physiology can reproduce the *direction* of the post-flight shifts seen in public Inspiration4 clinical data from OSDR (the same crew, and in part the same study, that LUNAR works with). It is shared here as a documented methods companion for LUNAR reviewers; the public snapshot linked above contains documentation, configuration, profiles and results, but not the simulator source code, so the runs cannot be re-executed from that link alone. It does not change any LUNAR data, script, output, or reference.

## Architecture (3 layers + 6 modules coupled through NF-κB)

| Layer | Role |
| --- | --- |
| **Layer 1 — Radiation environment** | Reads a mission profile (JSON; `LEO` for Inspiration4, `DEEP_SPACE` for an Artemis II software check) and computes time-resolved simple and complex DNA double-strand-break (DSB) production rates per CD34+ cell (GCR spectrum, geomagnetic cutoff, parameterized trapped protons in the South Atlantic Anomaly for LEO; lunar shielding and SPE events for deep space). |
| **Layer 2 — Damage/repair kinetics and six coupled pathways** | (0) DSB repair core (NHEJ + HR with Michaelis–Menten saturation, CD34+ cell cycle, Hill-type apoptosis branch); (1) glucocorticoids and lymphocyte redistribution; (2) mitochondrial ROS / 8-OHdG; (3) ATM/ATR–p53 signaling; (4) dsRNA sensors (PKR, RIG-I/MDA5, IRF3, OAS/RNase L); (5) plasma volume and erythropoiesis; (6) hepatorenal function. Modules 1–4 are coupled **non-linearly through a shared NF-κB node** (bilinear ROS×dsRNA synergy, Hill-type saturation, glucocorticoid-receptor transrepression). |
| **Layer 3 — Marker bridge and provenance adapter** | Projects Layer 2 states onto 17 clinical output markers and wraps a frozen verification CLI so that simulated outputs are always labeled `SIMULACION_CAPA3`; labels such as `REAL_ARTEMIS_II` or `CHIP_AVATAR` are rejected. |

The model is designed for low-resource hardware (peak RSS below 100 MB in the test runs; dependencies are limited to NumPy and SciPy for the model, plus pandas for building the proxy dataset).

## Data sources

- **Inspiration4 clinical proxy data:** Public OSDR files for crew `C001–C004` (N = 4), compared at R+1 versus pre-flight (mean of L-92, L-44 and L-3) and harmonized independently by the simulator. `OSD-575` (`LSDS-8`), the same study used in LUNAR's Inspiration4 harmonization, provides the Comprehensive Metabolic Panel (clinical chemistry), CRP from the cardiovascular multiplex panel, and cytokines from the immune multiplex panel. `OSD-569` (`LSDS-7`, CBC/hematology) is an external simulator input and is not part of LUNAR's current harmonization.
- **Terrestrial reference:** NHANES 2021–2023, used when building the proxy dataset (reference statistics and z-scores of the Inspiration4 values). It does not enter the directional comparison, which uses each crew member's R+1 versus pre-flight percent change. *Note:* this differs from the NHANES 1999–2018 reference used in the frozen Data Challenge baseline, and the reference-population question is still under discussion in LUNAR.
- **Reconstructed environment (not observed dosimetry):** Inspiration4 orbit (~585 km, 51.6°, 71 h) reconstructed by Kepler + J2 propagation; trapped-proton dose parameterized (AE9/AP9-LEO style); solar activity from NOAA GOES-16 and Oulu (Φ = 322 MV); GCR from the Badhwar–O'Neill 2014 model. Resulting simulated dose ≈ 1.87 mGy. No published cabin dosimetry time series was available.
- **Literature anchors:** physiological constants are tied to published sources with verified DOIs in the simulator repository. Parameters without a published value are explicitly tagged in `config_radiobiologia.json` as `SUPUESTO_EXPLORATORIO_SIN_FUENTE_PUBLICADA` (74 entries) or `SIN_RANGO_PUBLICADO` (22 entries). A few fixed Layer 3 coefficients (for albumin, globulin, monocytes and platelets) are defined directly in the Layer 3 code, outside the configuration file.
- **Not used:** no AVATAR bone-marrow-chip data and no Artemis II biological data (neither is available).

## Validation status (Inspiration4 proxy only)

- A DSB/apoptosis-only model shifted **0/17** markers at ~1.87 mGy in short LEO exposure.
- The full chain (Layer 1 → Layer 2 with 6 modules + NF-κB → Layer 3) shifts **17/17** markers and matches the direction of the observed C001–C004 group mean in **17/17** markers; **4/4** OSD-575 cytokines (IL-6, TNF-α, IP-10, IFN-γ) also match in direction. This 17/17 result is computed on the unfiltered source data (see the data-quality note below).
- **Data-quality sensitivity (C003, L-92, CBC).** The `OSD-569` CBC record for C003 at L-92 contains values outside the reference ranges given in the source file itself, for example absolute neutrophils 10.1 cells/µL (range 1500–7800), platelets 12.9 × 10³/µL (range 140–400), absolute monocytes 1997 cells/µL (range 200–950) and absolute lymphocytes 6826 cells/µL (range 850–3900). Because the pre-flight value is the mean of L-92, L-44 and L-3, this record affects C003's observed percent change in the CBC markers. In a documented sensitivity analysis that excludes this record from C003's pre-flight mean for the 8 CBC markers only (pre-flight = mean of L-44 and L-3; no value imputed or corrected), the observed group-mean direction reverses for monocytes (−3.02% → +6.65%) and platelets (+10.51% → −1.42%), and the directional agreement falls from **17/17** to **15/17**. The original data and results were not modified.
- Software checks: 26/26 automated tests passing.
- The Artemis II run is a *forward-only software check* with no observed counterpart.

## Limitations

1. **Overfitting risk.** Six modules with many exploratory parameters were compared against the mean of only N = 4 crew. A 17/17 directional match on group means is **not** evidence of out-of-sample predictive validity. Several exploratory gains (for example those for IL-6, TNF-α, CRP, IP-10, IFN-γ, glucose and lymphocyte redistribution) were chosen with knowledge of the Inspiration4 R+1 group means, and their entries in `config_radiobiologia.json` cite those observed means; the agreement in direction and magnitude is therefore not an independent test. The marker subset reserved a priori for the pre-registered out-of-sample criterion F3 (CRP, globulin, neutrophils, monocytes, ALT) was not used as a held-out test of this directional comparison.
2. **Heterogeneity not modeled.** The model produces one mean trajectory. For several markers (e.g., ALT, AST, creatinine, monocytes, platelets, total protein) individual crew members moved in opposite directions; only the group mean agrees.
3. **Proxy ≠ AVATAR.** The markers come from peripheral blood systemic chemistry and hematology, not from bone-marrow microfluidic-chip readouts.
4. **Marker panel differs from LUNAR's locked panel.** The simulator's 17 output markers (which include, for example, CRP, WBC subtypes, platelets and hemoglobin) are **not** the locked 17-variable chemistry panel of the Data Challenge baseline and are **not** an official OSDR or LUNAR panel. 8 variables overlap with LUNAR's locked panel (albumin, globulin, total protein, ALT, AST, alkaline phosphatase, creatinine and glucose).
5. **Reconstructed LEO environment** without cabin dosimetry (see Data sources).
6. **No extrapolation to Artemis II.** Three days in LEO (~1.87 mGy) do not represent HZE-dominated free-space exposure, a ~10-day mission, or SPE risk.
7. Outputs are descriptive and exploratory; they are not diagnostic, causal, or an operational risk score.

## Integrity and reproducibility

The original verification CLI and the pre-registered falsification criterion (v1) of the simulator are kept frozen in the author's working repository; their SHA-256 hashes are recorded in the public snapshot. A draft v2 criterion is archived for review and does not replace v1. Full architecture notes, the 17-marker comparison table, and parameter provenance are in the public snapshot's `docs/` folder and `config_radiobiologia.json` (see the snapshot link above).

## Requested review

This is a documentation-only contribution. Reviewers are asked to check the accuracy of how LUNAR's data and harmonization are described here, and the clarity of the epistemic separation (BETA / proxy / not AVATAR / not Artemis II).
