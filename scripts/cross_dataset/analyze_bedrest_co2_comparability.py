#!/usr/bin/env python3
"""Explore CO2 comparability and Mahalanobis sensitivity across LUNAR cohorts."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.linalg import pinvh

PROJECT_ROOT = Path(__file__).resolve().parents[2]
NHANES_DEFAULT = Path("output") / "Workbooks" / "nhanes_biopro_all_cycles_combined.csv"
I4_DEFAULT = Path("output") / "Workbooks" / "LUNAR_Inspiration4_OVERLAP_Summary_v1.xlsx"
BEDREST_DEFAULT = Path("output") / "Workbooks" / "LUNAR_BedRest_Campaign1_OVERLAP_Summary_v3.xlsx"
BEDREST_RAW_DEFAULT = (
    Path("data")
    / "raw"
    / "BR_UTMB"
    / "Campaign01"
    / "CRF"
    / "MR010G_Campaign_1_Flight_Chem_Profile.csv"
)
OUTPUT_DEFAULT = Path("output") / "exploratory" / "bedrest_co2_comparability"

PANEL_17 = [
    "ALBUMIN",
    "ALKALINE PHOSPHATASE",
    "ALT",
    "AST",
    "BILIRUBIN; TOTAL",
    "CALCIUM",
    "CARBON DIOXIDE",
    "CHLORIDE",
    "CREATININE",
    "GLUCOSE",
    "POTASSIUM",
    "PROTEIN; TOTAL",
    "SODIUM",
    "BUN",
    "GLOBULIN",
    "ALBUMIN/GLOBULIN RATIO",
    "BUN/CREATININE RATIO",
]
DERIVED_VARIABLES = {
    "GLOBULIN",
    "ALBUMIN/GLOBULIN RATIO",
    "BUN/CREATININE RATIO",
}
PANEL_14 = [variable for variable in PANEL_17 if variable not in DERIVED_VARIABLES]
SKEWED_VARIABLES = {
    "ALKALINE PHOSPHATASE",
    "ALT",
    "AST",
    "BILIRUBIN; TOTAL",
    "CREATININE",
    "GLUCOSE",
    "BUN",
    "BUN/CREATININE RATIO",
}
NHANES_MAP = {
    "ALBUMIN": "LBXSAL",
    "ALKALINE PHOSPHATASE": "LBXSAPSI",
    "ALT": "LBXSATSI",
    "AST": "LBXSASSI",
    "BILIRUBIN; TOTAL": "LBXSTB",
    "CALCIUM": "LBXSCA",
    "CARBON DIOXIDE": "LBXSC3SI",
    "CHLORIDE": "LBXSCLSI",
    "CREATININE": "LBXSCR",
    "GLUCOSE": "LBXSGL",
    "POTASSIUM": "LBXSKSI",
    "PROTEIN; TOTAL": "LBXSTP",
    "SODIUM": "LBXSNASI",
    "BUN": "LBXSBU",
    "GLOBULIN": "LBXSGB",
}
NHANES_SECOND_DAY_MAP = {
    "ALBUMIN": "LB2SAL",
    "ALKALINE PHOSPHATASE": "LB2SAPSI",
    "ALT": "LB2SATSI",
    "AST": "LB2SASSI",
    "BILIRUBIN; TOTAL": "LB2STB",
    "CALCIUM": "LB2SCA",
    "CARBON DIOXIDE": "LB2SC3SI",
    "CHLORIDE": "LB2SCLSI",
    "CREATININE": "LB2SCR",
    "GLUCOSE": "LB2SGL",
    "POTASSIUM": "LB2SKSI",
    "PROTEIN; TOTAL": "LB2STP",
    "SODIUM": "LB2SNASI",
    "BUN": "LB2SBU",
}
I4_PRE_TIMEPOINTS = {"L-92", "L-44", "L-3"}
I4_POST_TIMEPOINTS = {"R+1", "R+45", "R+82", "R+194"}
BR_PHASE_MAP = {
    "PRE_TEST": "Pre-BR",
    "IN_TEST": "In-BR",
    "POST_TEST": "Post-BR",
}
RIDGE = 1e-6
ANALYSIS_STATUS = "Exploratory / post-submission"


def parse_value_and_flags(value: object) -> tuple[float, str]:
    text = "" if value is None else str(value).strip()
    match = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", text)
    if not match:
        return np.nan, ""

    flags = set(re.findall(r"\(([A-Za-z]+)\)", text))
    direct_flag = re.match(r"\s*([A-Za-z])(?:\s|$|\()", text[match.end() :])
    if direct_flag:
        flags.add(direct_flag.group(1))
    return float(match.group(0)), ";".join(sorted(flag.upper() for flag in flags))


def load_raw_bedrest_co2(path: Path) -> pd.DataFrame:
    source = pd.read_csv(path, dtype=str, keep_default_na=False)
    value_column = "Carbon dioxide mmol/L"
    if value_column not in source.columns:
        raise ValueError(f"Bed Rest source is missing the expected column: {value_column}")

    rows = []
    for _, record in source.loc[source[value_column].str.strip().ne("")].iterrows():
        value, flags = parse_value_and_flags(record[value_column])
        flag_note = ""
        if "A" in flags.split(";"):
            flag_note = "A is described as repeat-analysis verification in the review slide."
        elif flags:
            flag_note = "H/L are retained as source value qualifiers."
        rows.append(
            {
                "Analysis_Status": ANALYSIS_STATUS,
                "Source_File": str(BEDREST_RAW_DEFAULT).replace("\\", "/"),
                "Source_Record_ID": record.get("ID", ""),
                "Subject_ID": record.get("Subject", ""),
                "Test_Phase": record.get("Test_Phase", ""),
                "BR_Day": record.get("BR_Day", ""),
                "Date": record.get("Date", ""),
                "Accession_Number": "Not present in source file",
                "Panel": record.get("Panel", ""),
                "Variable_Raw": value_column,
                "Value_Raw": record[value_column],
                "Value_Numeric": value,
                "Value_Flag": flags,
                "Abnormal_Flag": ";".join(flag for flag in flags.split(";") if flag in {"H", "L"}),
                "Repeat_Verification_Flag": "A" if "A" in flags.split(";") else "",
                "Unit": "mmol/L",
                "Analyzer": "",
                "Specimen_Matrix": "",
                "Measurement_Method": "",
                "Metadata_Note": (
                    "Analyzer, specimen matrix, and method are not reported in the raw "
                    "file or docs/BedRest/README.md."
                ),
                "Flag_Note": flag_note,
            }
        )
    return pd.DataFrame(rows)


def summarize_nhanes_co2(path: Path) -> pd.DataFrame:
    data = pd.read_csv(path, low_memory=False)
    required = {"nhanes_cycle", "source_file", "SEQN", "LBXSC3SI", "LB2SC3SI"}
    missing = required.difference(data.columns)
    if missing:
        raise ValueError(f"NHANES file is missing required columns: {sorted(missing)}")

    rows = []
    for cycle, cycle_data in data.groupby("nhanes_cycle", dropna=False, sort=True):
        for variable in ("LBXSC3SI", "LB2SC3SI"):
            values = pd.to_numeric(cycle_data[variable], errors="coerce")
            valid = values.dropna()
            if valid.empty:
                continue
            rows.append(
                {
                    "Analysis_Status": ANALYSIS_STATUS,
                    "NHANES_Cycle": cycle,
                    "Source_Variable": variable,
                    "Source_Files": "; ".join(
                        sorted(cycle_data.loc[valid.index, "source_file"].dropna().astype(str).unique())
                    ),
                    "N_Records": int(valid.size),
                    "N_Unique_SEQN": int(cycle_data.loc[valid.index, "SEQN"].nunique()),
                    "Mean_mmol_L": float(valid.mean()),
                    "SD_mmol_L": float(valid.std(ddof=1)),
                    "Median_mmol_L": float(valid.median()),
                    "P95_mmol_L": float(valid.quantile(0.95)),
                }
            )
    return pd.DataFrame(rows)


def load_nhanes_reference(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path, low_memory=False)
    if "SEQN" not in raw:
        raise ValueError("NHANES file must contain SEQN for participant-level de-duplication.")

    output = pd.DataFrame(index=raw.index)
    output["SEQN"] = raw["SEQN"]
    for variable, primary in NHANES_MAP.items():
        values = pd.to_numeric(raw[primary], errors="coerce") if primary in raw else pd.Series(np.nan, index=raw.index)
        secondary = NHANES_SECOND_DAY_MAP.get(variable)
        if secondary and secondary in raw:
            values = values.combine_first(pd.to_numeric(raw[secondary], errors="coerce"))
        output[variable] = values

    output["ALBUMIN/GLOBULIN RATIO"] = output["ALBUMIN"] / output["GLOBULIN"]
    output["BUN/CREATININE RATIO"] = output["BUN"] / output["CREATININE"]
    for variable in PANEL_17:
        output.loc[output[variable] <= 0, variable] = np.nan

    # Keep the first non-null result for each assay among duplicate SEQN rows.
    return output.groupby("SEQN", as_index=False)[PANEL_17].first()


def load_i4_profiles(path: Path) -> pd.DataFrame:
    data = pd.read_excel(path, sheet_name="Overlap_Data")
    required = {"Subject_ID", "Timepoint", "Variable", "Value"}
    missing = required.difference(data.columns)
    if missing:
        raise ValueError(f"Inspiration4 workbook is missing required columns: {sorted(missing)}")
    data = data.loc[data["Variable"].isin(PANEL_17)].copy()
    data["Value"] = pd.to_numeric(data["Value"], errors="coerce")
    data["Analysis_Phase"] = np.select(
        [data["Timepoint"].isin(I4_PRE_TIMEPOINTS), data["Timepoint"].isin(I4_POST_TIMEPOINTS)],
        ["Preflight", "Postflight"],
        default="",
    )
    data = data.loc[data["Analysis_Phase"].ne("")]
    wide = (
        data.groupby(["Subject_ID", "Analysis_Phase", "Variable"], as_index=False)["Value"]
        .mean()
        .pivot(index=["Subject_ID", "Analysis_Phase"], columns="Variable", values="Value")
        .reset_index()
    )
    return add_derived_variables(wide)


def load_raw_i4_co2(path: Path) -> pd.DataFrame:
    data = pd.read_excel(path, sheet_name="Overlap_Data")
    co2 = data.loc[data["Variable"].eq("CARBON DIOXIDE")].copy()
    co2["Value"] = pd.to_numeric(co2["Value"], errors="coerce")
    co2.insert(0, "Analysis_Status", ANALYSIS_STATUS)
    co2["Unit_Metadata"] = (
        "Not specified in overlap workbook; Units_Audit refers to source CMP/Eve metadata."
    )
    return co2[
        ["Analysis_Status", "Subject_ID", "Timepoint", "Variable", "Value", "Source_Column", "Unit_Metadata"]
    ]


def load_bedrest_profiles(workbook_path: Path, raw_path: Path) -> pd.DataFrame:
    data = pd.read_excel(workbook_path, sheet_name="Overlap_Data")
    required = {"Subject_ID", "Test_Phase", "Inspiration4_Variable", "Value_Numeric"}
    missing = required.difference(data.columns)
    if missing:
        raise ValueError(f"Bed Rest workbook is missing required columns: {sorted(missing)}")
    data["Inspiration4_Variable"] = data["Inspiration4_Variable"].replace(
        {"UREA NITROGEN (BUN)": "BUN"}
    )
    data = data.loc[
        data["Inspiration4_Variable"].isin(PANEL_17)
        & data["Test_Phase"].isin(BR_PHASE_MAP)
    ].copy()
    data["Value_Numeric"] = pd.to_numeric(data["Value_Numeric"], errors="coerce")

    # Replace baseline mixed-source calcium rows in memory with Flight Chemistry mg/dL rows.
    data = data.loc[data["Inspiration4_Variable"].ne("CALCIUM")]
    raw = pd.read_csv(raw_path, dtype=str, keep_default_na=False)
    calcium_column = "Calcium mg/dL"
    if calcium_column not in raw.columns:
        raise ValueError(f"Bed Rest source is missing the expected column: {calcium_column}")
    calcium_rows = []
    for _, record in raw.loc[raw["Subject"].isin({"C1G0001", "C1G0002", "C1G0003"})].iterrows():
        value, _ = parse_value_and_flags(record[calcium_column])
        if np.isfinite(value):
            calcium_rows.append(
                {
                    "Subject_ID": record["Subject"],
                    "Test_Phase": record["Test_Phase"],
                    "Inspiration4_Variable": "CALCIUM",
                    "Value_Numeric": value,
                }
            )
    if not calcium_rows:
        raise ValueError("No direct Flight Chemistry calcium values were found.")
    data = pd.concat([data, pd.DataFrame(calcium_rows)], ignore_index=True, sort=False)

    phase_data = data.groupby(
        ["Subject_ID", "Test_Phase", "Inspiration4_Variable"], as_index=False
    )["Value_Numeric"].mean()
    wide = phase_data.pivot(
        index=["Subject_ID", "Test_Phase"],
        columns="Inspiration4_Variable",
        values="Value_Numeric",
    ).reset_index()
    wide = wide.rename(columns={"Test_Phase": "Analysis_Phase"})
    wide["Analysis_Phase"] = wide["Analysis_Phase"].map(BR_PHASE_MAP)
    return add_derived_variables(wide)


def add_derived_variables(profiles: pd.DataFrame) -> pd.DataFrame:
    if "GLOBULIN" not in profiles:
        profiles["GLOBULIN"] = profiles["PROTEIN; TOTAL"] - profiles["ALBUMIN"]
    else:
        profiles["GLOBULIN"] = profiles["GLOBULIN"].fillna(
            profiles["PROTEIN; TOTAL"] - profiles["ALBUMIN"]
        )
    if "ALBUMIN/GLOBULIN RATIO" not in profiles:
        profiles["ALBUMIN/GLOBULIN RATIO"] = np.nan
    profiles["ALBUMIN/GLOBULIN RATIO"] = profiles["ALBUMIN/GLOBULIN RATIO"].fillna(
        profiles["ALBUMIN"] / profiles["GLOBULIN"]
    )
    if "BUN/CREATININE RATIO" not in profiles:
        profiles["BUN/CREATININE RATIO"] = np.nan
    profiles["BUN/CREATININE RATIO"] = profiles["BUN/CREATININE RATIO"].fillna(
        profiles["BUN"] / profiles["CREATININE"]
    )
    return profiles


def transform_values(data: pd.DataFrame, variables: list[str]) -> pd.DataFrame:
    transformed = data[variables].apply(pd.to_numeric, errors="coerce").copy()
    for variable in variables:
        transformed.loc[transformed[variable] <= 0, variable] = np.nan
        if variable in SKEWED_VARIABLES:
            transformed[variable] = np.log(transformed[variable])
    return transformed


def fit_reference(reference: pd.DataFrame, variables: list[str]) -> dict[str, object]:
    transformed = transform_values(reference, variables).dropna(subset=variables)
    if len(transformed) <= len(variables):
        raise ValueError(
            f"Not enough complete NHANES rows for {len(variables)} markers: {len(transformed)}"
        )
    mean = transformed.mean(axis=0)
    sd = transformed.std(axis=0, ddof=1)
    if sd.isna().any() or (sd == 0).any():
        raise ValueError(f"NHANES reference has invalid standard deviations for {variables}")
    standardized = (transformed - mean) / sd
    covariance = np.cov(standardized.to_numpy(dtype=float), rowvar=False)
    covariance += np.eye(len(variables)) * RIDGE
    inverse_covariance = pinvh(covariance)
    centroid = standardized.mean(axis=0).to_numpy(dtype=float)
    return {
        "N": len(standardized),
        "Mean": mean,
        "SD": sd,
        "Centroid": centroid,
        "Inverse_Covariance": inverse_covariance,
    }


def distance_squared(vector: np.ndarray, reference: dict[str, object]) -> tuple[float, np.ndarray]:
    delta = vector - reference["Centroid"]
    inverse_covariance = reference["Inverse_Covariance"]
    return float(delta @ inverse_covariance @ delta), delta


def analyze_targets(
    reference_data: pd.DataFrame,
    targets: list[tuple[str, pd.DataFrame]],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    score_rows = []
    sensitivity_rows = []
    reference_fits: dict[tuple[str, bool], dict[str, object]] = {}
    panels = [
        ("17-marker panel (14 direct + 3 derived)", PANEL_17),
        ("14-marker direct-only panel", PANEL_14),
    ]

    for panel_label, panel in panels:
        for keep_co2 in (True, False):
            variables = panel if keep_co2 else [v for v in panel if v != "CARBON DIOXIDE"]
            fit = fit_reference(reference_data, variables)
            reference_fits[(panel_label, keep_co2)] = fit
            fit_data = transform_values(reference_data, variables).dropna(subset=variables)
            for dataset, profiles in targets:
                transformed = transform_values(profiles, variables)
                for index, row in profiles.iterrows():
                    vector = transformed.loc[index, variables]
                    missing = vector.index[vector.isna()].tolist()
                    base = {
                        "Analysis_Status": ANALYSIS_STATUS,
                        "Dataset": dataset,
                        "Subject_ID": row["Subject_ID"],
                        "Phase": row["Analysis_Phase"],
                        "Panel": panel_label,
                        "CO2_Included": keep_co2,
                        "N_Markers": len(variables),
                        "NHANES_Reference_N": fit["N"],
                        "N_Missing_Markers": len(missing),
                        "Missing_Markers": "; ".join(missing),
                    }
                    co2_score = None
                    if keep_co2:
                        co2_value = row.get("CARBON DIOXIDE", np.nan)
                        co2_valid = pd.notna(co2_value) and pd.notna(fit["Mean"]["CARBON DIOXIDE"])
                        co2_score = {
                            "CO2_Value_Reported": co2_value,
                            "Target_CO2_Unit_Status": (
                                "mmol/L from raw source column"
                                if dataset == "Bed Rest"
                                else "Not specified in workbook; z-score assumes mmol/L without conversion"
                            ),
                            "NHANES_CO2_Mean_mmol_L": float(fit["Mean"]["CARBON DIOXIDE"]),
                            "NHANES_CO2_SD_mmol_L": float(fit["SD"]["CARBON DIOXIDE"]),
                            "CO2_Z_Score": (
                                float(
                                    (co2_value - fit["Mean"]["CARBON DIOXIDE"])
                                    / fit["SD"]["CARBON DIOXIDE"]
                                )
                                if co2_valid
                                else np.nan
                            ),
                            "Mahalanobis_D2": np.nan,
                            "Mahalanobis_Distance": np.nan,
                            "CO2_D2_Component": np.nan,
                            "CO2_D2_Component_Pct": np.nan,
                        }
                    if missing:
                        sensitivity_rows.append(
                            {**base, "Mahalanobis_D2": np.nan, "Mahalanobis_Distance": np.nan}
                        )
                        if co2_score is not None:
                            score_rows.append({**base, **co2_score})
                        continue

                    standardized_vector = (
                        vector.to_numpy(dtype=float) - fit["Mean"].to_numpy(dtype=float)
                    ) / fit["SD"].to_numpy(dtype=float)
                    d2, delta = distance_squared(standardized_vector, fit)
                    sensitivity_rows.append(
                        {
                            **base,
                            "Mahalanobis_D2": d2,
                            "Mahalanobis_Distance": float(np.sqrt(max(d2, 0.0))),
                        }
                    )
                    if keep_co2:
                        co2_index = variables.index("CARBON DIOXIDE")
                        co2_term = float(
                            delta[co2_index]
                            * (fit["Inverse_Covariance"] @ delta)[co2_index]
                        )
                        score_rows.append(
                            {
                                **base,
                                **co2_score,
                                "Mahalanobis_D2": d2,
                                "Mahalanobis_Distance": float(np.sqrt(max(d2, 0.0))),
                                "CO2_D2_Component": co2_term,
                                "CO2_D2_Component_Pct": (
                                    100.0 * co2_term / d2 if d2 != 0 else np.nan
                                ),
                                "CO2_D2_Component_Definition": (
                                    "delta_CO2 * (inverse_covariance @ delta)_CO2; "
                                    "may be negative due to covariance cross-terms"
                                ),
                            }
                        )

    scores = pd.DataFrame(score_rows)
    sensitivity = pd.DataFrame(sensitivity_rows)
    bedrest_summary = (
        sensitivity.loc[sensitivity["Dataset"].eq("Bed Rest")]
        .groupby(["Panel", "CO2_Included", "Phase"], as_index=False)
        .agg(
            N=("Mahalanobis_Distance", "count"),
            Median_Distance=("Mahalanobis_Distance", "median"),
            Mean_Distance=("Mahalanobis_Distance", "mean"),
        )
    )
    median_differences = (
        bedrest_summary.pivot(
            index=["Panel", "Phase"], columns="CO2_Included", values="Median_Distance"
        )
        .assign(
            Delta_Median_Distance=lambda frame: frame[True] - frame[False]
        )["Delta_Median_Distance"]
        .rename("Delta_Median_Distance_CO2_Retained_Minus_Excluded")
        .reset_index()
    )
    bedrest_summary = bedrest_summary.merge(median_differences, on=["Panel", "Phase"], how="left")
    return scores, sensitivity, bedrest_summary


def plot_sensitivity(summary: pd.DataFrame, output_path: Path) -> None:
    phase_order = ["Pre-BR", "In-BR", "Post-BR"]
    line_order = [
        ("17-marker panel (14 direct + 3 derived)", True, "17 markers, CO2 retained"),
        ("17-marker panel (14 direct + 3 derived)", False, "16 markers, CO2 removed from 17"),
        ("14-marker direct-only panel", True, "14 direct markers, CO2 retained"),
        ("14-marker direct-only panel", False, "13 markers, CO2 removed from 14"),
    ]
    fig, axis = plt.subplots(figsize=(9, 5.5))
    for panel, keep_co2, label in line_order:
        subset = summary.loc[
            summary["Panel"].eq(panel) & summary["CO2_Included"].eq(keep_co2)
        ].set_index("Phase").reindex(phase_order)
        axis.plot(
            phase_order,
            subset["Median_Distance"],
            marker="o",
            linewidth=2,
            label=label,
        )

    axis.set_xlabel("UTMB Bed Rest phase")
    axis.set_ylabel("Median Mahalanobis distance, D (unitless)")
    axis.set_title("Bed Rest Mahalanobis sensitivity to CO2 inclusion")
    axis.grid(axis="y", alpha=0.25)
    axis.legend(frameon=False, loc="best")
    fig.tight_layout(rect=(0, 0.12, 1, 1))
    fig.text(
        0.5,
        0.035,
        f"{ANALYSIS_STATUS}; n=3 participants per phase; 17-marker basis includes 3 derived variables.",
        ha="center",
        fontsize=9,
    )
    fig.savefig(output_path, dpi=300)
    plt.close(fig)


def write_outputs(
    output_dir: Path,
    raw_co2: pd.DataFrame,
    i4_co2: pd.DataFrame,
    cycle_summary: pd.DataFrame,
    scores: pd.DataFrame,
    sensitivity: pd.DataFrame,
    bedrest_summary: pd.DataFrame,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_co2.to_csv(output_dir / "bedrest_co2_raw_source_records_exploratory_post_submission.csv", index=False)
    i4_co2.to_csv(output_dir / "inspiration4_co2_source_records_exploratory_post_submission.csv", index=False)
    cycle_summary.to_csv(output_dir / "nhanes_co2_cycle_summary_exploratory_post_submission.csv", index=False)
    scores.to_csv(output_dir / "co2_zscore_d2_contributions_exploratory_post_submission.csv", index=False)
    sensitivity.to_csv(output_dir / "mahalanobis_co2_sensitivity_long_exploratory_post_submission.csv", index=False)
    bedrest_summary.to_csv(
        output_dir / "mahalanobis_co2_sensitivity_phase_summary_exploratory_post_submission.csv",
        index=False,
    )
    plot_sensitivity(
        bedrest_summary,
        output_dir / "bedrest_co2_mahalanobis_sensitivity_exploratory_post_submission.png",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nhanes", type=Path, default=NHANES_DEFAULT)
    parser.add_argument("--i4-workbook", type=Path, default=I4_DEFAULT)
    parser.add_argument("--bedrest-workbook", type=Path, default=BEDREST_DEFAULT)
    parser.add_argument("--bedrest-raw", type=Path, default=BEDREST_RAW_DEFAULT)
    parser.add_argument("--outdir", type=Path, default=OUTPUT_DEFAULT)
    args = parser.parse_args()

    def rooted(path: Path) -> Path:
        return path if path.is_absolute() else PROJECT_ROOT / path

    nhanes_path = rooted(args.nhanes)
    i4_path = rooted(args.i4_workbook)
    bedrest_path = rooted(args.bedrest_workbook)
    raw_path = rooted(args.bedrest_raw)
    output_dir = rooted(args.outdir)
    for path in (nhanes_path, i4_path, bedrest_path, raw_path):
        if not path.is_file():
            raise FileNotFoundError(f"Required input file does not exist: {path}")

    raw_co2 = load_raw_bedrest_co2(raw_path)
    raw_co2["Source_File"] = raw_path.relative_to(PROJECT_ROOT).as_posix()
    i4_co2 = load_raw_i4_co2(i4_path)
    cycle_summary = summarize_nhanes_co2(nhanes_path)
    reference = load_nhanes_reference(nhanes_path)
    i4 = load_i4_profiles(i4_path)
    bedrest = load_bedrest_profiles(bedrest_path, raw_path)
    scores, sensitivity, bedrest_summary = analyze_targets(
        reference,
        [("Bed Rest", bedrest), ("Inspiration4", i4)],
    )
    write_outputs(output_dir, raw_co2, i4_co2, cycle_summary, scores, sensitivity, bedrest_summary)

    print(f"NHANES combined rows: {pd.read_csv(nhanes_path, usecols=['SEQN']).shape[0]}")
    print(f"NHANES unique reference participants: {reference['SEQN'].nunique()}")
    print(f"Bed Rest CO2 raw source rows: {len(raw_co2)}")
    print(f"Inspiration4 CO2 overlap rows: {len(i4_co2)}")
    print(f"Bed Rest participant-phase rows: {len(bedrest)}")
    print(f"Inspiration4 participant-phase rows: {len(i4)}")
    print("NHANES CO2 cycle summary:")
    print(cycle_summary.to_string(index=False))
    print("CO2 z-scores and D2 contribution percentages:")
    print(scores.to_string(index=False))
    print("Bed Rest Mahalanobis sensitivity medians:")
    print(bedrest_summary.to_string(index=False))
    print(f"Outputs written to {output_dir.relative_to(PROJECT_ROOT).as_posix()}")


if __name__ == "__main__":
    main()
