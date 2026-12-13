#!/usr/bin/env python3
"""Compare exploratory Bed Rest calcium source policies without changing defaults."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "bedrest"))
sys.path.insert(0, str(REPO_ROOT / "scripts" / "cross_dataset"))

import build_bedrest_campaign1_overlap_summary as bedrest_builder
import lunar_final18_statistical_comparison as final18
import lunar_full_reference_mahalanobis as full_reference


OUTPUT_DIR = REPO_ROOT / "output" / "exploratory" / "bedrest_calcium_fix"
RAW_DIR = REPO_ROOT / "data" / "raw" / "BR_UTMB" / "Campaign01" / "CRF"
CURRENT_WORKBOOK = OUTPUT_DIR / (
    "LUNAR_BedRest_Campaign1_OVERLAP_v3_exploratory_post_submission_Summary.xlsx"
)
BASELINE_WORKBOOK = (
    REPO_ROOT / "output" / "Workbooks" / "LUNAR_BedRest_Campaign1_OVERLAP_Summary_v3.xlsx"
)
NHANES_CSV = REPO_ROOT / "output" / "Workbooks" / "nhanes_biopro_all_cycles_combined.csv"
I4_WORKBOOK = REPO_ROOT / "output" / "Workbooks" / "LUNAR_Inspiration4_OVERLAP_Summary_v1.xlsx"
ICP_SOURCE = "MR016G_Campaign_1_Nutritional_Status_Assessment_Bone_Marker_Panel.csv"
FLIGHT_CHEM_SOURCE = "MR010G_Campaign_1_Flight_Chem_Profile.csv"
SCENARIOS = {
    "A": {
        "label": "Flight Chemistry + ICP (current PR policy)",
        "sources": {FLIGHT_CHEM_SOURCE, ICP_SOURCE},
    },
    "B": {
        "label": "Flight Chemistry only",
        "sources": {FLIGHT_CHEM_SOURCE},
    },
    "C": {
        "label": "ICP mg/dL only",
        "sources": {ICP_SOURCE},
    },
}
PHASE_GROUPS = {
    "PRE_TEST": "Pre-BR",
    "IN_TEST": "In-BR",
    "POST_TEST": "Post-BR",
}


def load_bedrest_rows() -> pd.DataFrame:
    master = bedrest_builder.build_master_long(RAW_DIR)
    return master[
        master["Subject_ID"].isin(bedrest_builder.OVERLAP_COHORT)
        & master["Inspiration4_Variable"].eq("CALCIUM")
    ].copy()


def make_scenario_data(
    base: pd.DataFrame,
    calcium_rows: pd.DataFrame,
    ionized_rows: pd.DataFrame | None = None,
) -> pd.DataFrame:
    other_variables = base[base["Inspiration4_Variable"].ne("CALCIUM")].copy()
    calcium_rows = calcium_rows.copy()
    calcium_rows["Derivation_Method"] = "Measured"
    for column in ("Derived_From", "Calculation_Formula", "Component_Values"):
        if column not in calcium_rows.columns:
            calcium_rows[column] = pd.NA
    parts = [other_variables, calcium_rows]
    if ionized_rows is not None:
        parts.append(ionized_rows.copy())
    data = pd.concat(parts, ignore_index=True, sort=False)
    data["Variable_Canonical"] = data["Inspiration4_Variable"]
    return data


def calculate_calcium_summary(
    scenario: str,
    label: str,
    data: pd.DataFrame,
    nhanes_reference: pd.DataFrame,
) -> tuple[list[dict], pd.DataFrame]:
    wide = final18.prepare_bedrest_wide(data)
    calcium_ref = nhanes_reference.loc[nhanes_reference["Variable"].eq("CALCIUM")].iloc[0]
    reference_mean = float(calcium_ref["NHANES_Mean"])
    reference_sd = float(calcium_ref["NHANES_SD"])

    phase_rows = []
    for phase, phase_group in (
        ("Pre-BR", "BR_Pre"),
        ("In-BR", "BR_In"),
        ("Post-BR", "BR_Post"),
    ):
        values = wide.loc[wide["Phase_Group"].eq(phase_group), "CALCIUM"].dropna()
        if values.size != len(bedrest_builder.OVERLAP_COHORT):
            raise ValueError(
                f"{scenario} {phase} has {values.size} calcium profiles; expected "
                f"{len(bedrest_builder.OVERLAP_COHORT)}."
            )
        phase_rows.append(
            {
                "Scenario": scenario,
                "Policy": label,
                "Phase": phase,
                "N_Subject_Phase_Profiles": int(values.size),
                "N_Source_Measurements": int(
                    data.loc[
                        data["Test_Phase"].map(PHASE_GROUPS).eq(phase)
                        & data["Inspiration4_Variable"].eq("CALCIUM"),
                        "Value_Numeric",
                    ].notna().sum()
                ),
                "Mean_Calcium_mg_dL": float(values.mean()),
                "Mean_Calcium_Z": float(((values - reference_mean) / reference_sd).mean()),
            }
        )
    return phase_rows, wide


def calculate_mahalanobis_medians(
    data: pd.DataFrame, nhanes: pd.DataFrame, inspiration4: pd.DataFrame
) -> dict[str, float]:
    with tempfile.TemporaryDirectory(prefix="lunar-calcium-policy-") as temp_dir:
        workbook = Path(temp_dir) / "bedrest_policy_input.xlsx"
        with pd.ExcelWriter(workbook, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name="Overlap_Data", index=False)
        bedrest = full_reference.load_bedrest(workbook)

    nh_z, i4_z, br_z, _, _ = full_reference.transform_data(nhanes, inspiration4, bedrest)
    _, phase_summary, _, _, _ = full_reference.compute_full_reference_distances(
        nh_z, i4_z, br_z, inspiration4, bedrest
    )
    summary = phase_summary.loc[phase_summary["Dataset"].eq("Bed Rest")]
    return dict(zip(summary["Phase"], summary["Median"]))


def main() -> None:
    base = pd.read_excel(BASELINE_WORKBOOK, sheet_name="Overlap_Data")
    rebuilt = pd.read_excel(CURRENT_WORKBOOK, sheet_name="Overlap_Data")
    ionized_rows = rebuilt[
        rebuilt["Inspiration4_Variable"].eq("IONIZED CALCIUM")
    ].copy()
    calcium_rows = load_bedrest_rows()

    nhanes = full_reference.load_nhanes(NHANES_CSV)
    inspiration4 = full_reference.load_i4(I4_WORKBOOK)
    nhanes_final18 = final18.add_derived_nhanes_variables(
        pd.read_csv(NHANES_CSV, low_memory=False)
    )
    nhanes_map = final18.read_nhanes_overlap_map(
        REPO_ROOT / "output" / "Workbooks" / "LUNAR_NHANES_OVERLAP_Summary_v2.xlsx"
    )
    nhanes_reference = final18.make_nhanes_reference(nhanes_final18, nhanes_map)

    scenario_results = []
    for code, specification in SCENARIOS.items():
        rows = calcium_rows[
            calcium_rows["Source_File"].isin(specification["sources"])
        ].copy()
        if code == "C":
            rows = rows[rows["Unit"].astype(str).str.strip().str.lower().eq("mg/dl")]
        data = make_scenario_data(base, rows, ionized_rows)
        calcium_summary, _ = calculate_calcium_summary(
            code, specification["label"], data, nhanes_reference
        )
        mahalanobis = calculate_mahalanobis_medians(data, nhanes, inspiration4)
        for row in calcium_summary:
            row["Median_Mahalanobis"] = float(mahalanobis[row["Phase"]])
        scenario_results.extend(calcium_summary)

    scenario_frame = pd.DataFrame(scenario_results)
    scenario_frame.to_csv(
        OUTPUT_DIR / "calcium_source_policy_comparison_exploratory_post_submission.csv",
        index=False,
    )

    baseline_calcium = base[base["Inspiration4_Variable"].eq("CALCIUM")].copy()
    baseline_calcium["Unit"] = "mg/dL"
    baseline_data = make_scenario_data(base, baseline_calcium)
    baseline_summary, _ = calculate_calcium_summary(
        "Baseline", "Pre-fix baseline workbook (mixed calcium units)", baseline_data, nhanes_reference
    )
    baseline_mahalanobis = calculate_mahalanobis_medians(
        baseline_data, nhanes, inspiration4
    )
    for row in baseline_summary:
        row["Mean_Calcium_Raw_Mixed_Units"] = row["Mean_Calcium_mg_dL"]
        row["Median_Mahalanobis"] = float(baseline_mahalanobis[row["Phase"]])
    current_summary = scenario_frame.loc[scenario_frame["Scenario"].eq("A")]
    before_after = []
    for phase in ("Pre-BR", "In-BR", "Post-BR"):
        old = next(row for row in baseline_summary if row["Phase"] == phase)
        new = current_summary.loc[current_summary["Phase"].eq(phase)].iloc[0]
        before_after.append(
            {
                "Phase": phase,
                "Baseline_Calcium_Raw_Mixed_Units": old["Mean_Calcium_Raw_Mixed_Units"],
                "Corrected_Calcium_mg_dL": new["Mean_Calcium_mg_dL"],
                "Baseline_Calcium_Mean_Z_Mixed_Units": old["Mean_Calcium_Z"],
                "Corrected_Calcium_Mean_Z": new["Mean_Calcium_Z"],
                "Baseline_Mahalanobis_Median": old["Median_Mahalanobis"],
                "Corrected_Mahalanobis_Median": new["Median_Mahalanobis"],
                "Input_Note": "Same NHANES reference, Inspiration4 workbook, and non-calcium Bed Rest variables; baseline calcium is read from the pre-fix workbook and includes mixed units/ionized calcium.",
            }
        )
    pd.DataFrame(before_after).to_csv(
        OUTPUT_DIR / "calcium_before_after_exploratory_post_submission.csv",
        index=False,
    )

    print("Exploratory / post-submission calcium source policy comparison")
    print(scenario_frame.to_string(index=False, float_format=lambda value: f"{value:.4f}"))
    print("\nBefore/after comparison")
    print(pd.DataFrame(before_after).to_string(index=False, float_format=lambda value: f"{value:.4f}"))


if __name__ == "__main__":
    main()
