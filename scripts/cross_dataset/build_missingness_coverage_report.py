#!/usr/bin/env python3
"""Build an exploratory missingness and coverage report without changing inputs."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "output" / "exploratory" / "missingness_report"
BR_MASTER = ROOT / "output" / "Workbooks" / "Campaign1_Master_Long_REAL.xlsx"
I4_CMP = (
    ROOT
    / "data"
    / "raw"
    / "Inspiration4"
    / "LSDS-8_Comprehensive_Metabolic_Panel_CMP.upload_SUBMITTED.csv"
)
NHANES_ALL_CYCLES = (
    ROOT / "output" / "Workbooks" / "nhanes_biopro_all_cycles_combined.csv"
)

BR_SUBJECTS = ["C1G0001", "C1G0002", "C1G0003"]
BR_PHASES = ["PRE_TEST", "IN_TEST", "POST_TEST"]
I4_SUBJECTS = ["C001", "C002", "C003", "C004"]
I4_PHASE_TIMEPOINTS = {
    "Preflight": ["L-92", "L-44", "L-3"],
    "Postflight": ["R+1", "R+45", "R+82", "R+194"],
}

DIRECT_MARKERS = [
    "Albumin",
    "Alkaline phosphatase",
    "ALT",
    "AST",
    "Total bilirubin",
    "BUN",
    "Calcium",
    "Carbon dioxide",
    "Chloride",
    "Creatinine",
    "Glucose",
    "Potassium",
    "Total protein",
    "Sodium",
]
DERIVED_MARKERS = ["Globulin", "A/G ratio", "BUN/Cr"]
PANEL_MARKERS = DIRECT_MARKERS + DERIVED_MARKERS
UNITS = {
    "Albumin": "g/dL",
    "Alkaline phosphatase": "U/L",
    "ALT": "U/L",
    "AST": "U/L",
    "Total bilirubin": "mg/dL",
    "BUN": "mg/dL",
    "Calcium": "mg/dL",
    "Carbon dioxide": "mmol/L",
    "Chloride": "mmol/L",
    "Creatinine": "mg/dL",
    "Glucose": "mg/dL",
    "Potassium": "mmol/L",
    "Total protein": "g/dL",
    "Sodium": "mmol/L",
    "Globulin": "g/dL",
    "A/G ratio": "ratio",
    "BUN/Cr": "ratio",
}

BR_VARIABLES = {
    "ALBUMIN": "Albumin",
    "ALKALINE PHOSPHATASE": "Alkaline phosphatase",
    "ALT": "ALT",
    "AST": "AST",
    "BILIRUBIN; TOTAL": "Total bilirubin",
    "UREA NITROGEN (BUN)": "BUN",
    "CALCIUM": "Calcium",
    "CARBON DIOXIDE": "Carbon dioxide",
    "CHLORIDE": "Chloride",
    "CREATININE": "Creatinine",
    "GLUCOSE": "Glucose",
    "POTASSIUM": "Potassium",
    "PROTEIN; TOTAL": "Total protein",
    "SODIUM": "Sodium",
}
I4_VARIABLES = {
    "ALBUMIN": "Albumin",
    "ALKALINE PHOSPHATASE": "Alkaline phosphatase",
    "ALT": "ALT",
    "AST": "AST",
    "BILIRUBIN; TOTAL": "Total bilirubin",
    "UREA NITROGEN (BUN)": "BUN",
    "CALCIUM": "Calcium",
    "CARBON DIOXIDE": "Carbon dioxide",
    "CHLORIDE": "Chloride",
    "CREATININE": "Creatinine",
    "GLUCOSE": "Glucose",
    "POTASSIUM": "Potassium",
    "PROTEIN; TOTAL": "Total protein",
    "SODIUM": "Sodium",
    "GLOBULIN": "Globulin",
    "ALBUMIN/GLOBULIN RATIO": "A/G ratio",
    "BUN/CREATININE RATIO": "BUN/Cr",
}

NHANES_PRIMARY = {
    "Albumin": "LBXSAL",
    "Alkaline phosphatase": "LBXSAPSI",
    "ALT": "LBXSATSI",
    "AST": "LBXSASSI",
    "Total bilirubin": "LBXSTB",
    "BUN": "LBXSBU",
    "Calcium": "LBXSCA",
    "Carbon dioxide": "LBXSC3SI",
    "Chloride": "LBXSCLSI",
    "Creatinine": "LBXSCR",
    "Glucose": "LBXSGL",
    "Potassium": "LBXSKSI",
    "Total protein": "LBXSTP",
    "Sodium": "LBXSNASI",
}
NHANES_SECONDARY = {
    "Albumin": "LB2SAL",
    "Alkaline phosphatase": "LB2SAPSI",
    "ALT": "LB2SATSI",
    "AST": "LB2SASSI",
    "Total bilirubin": "LB2STB",
    "BUN": "LB2SBU",
    "Calcium": "LB2SCA",
    "Carbon dioxide": "LB2SC3SI",
    "Chloride": "LB2SCLSI",
    "Creatinine": "LB2SCR",
    "Glucose": "LB2SGL",
    "Potassium": "LB2SKSI",
    "Total protein": "LB2STP",
    "Sodium": "LB2SNASI",
}

BR_PROTEIN_SOURCE = (
    "MR016G_Campaign_1_Nutritional_Status_Assessment_Protein.csv"
)
BR_FLIGHT_CHEM_SOURCE = "MR010G_Campaign_1_Flight_Chem_Profile.csv"
BR_ICP_SOURCE = (
    "MR016G_Campaign_1_Nutritional_Status_Assessment_Bone_Marker_Panel.csv"
)
BR_IONIZED_SOURCE = "MR016G_Campaign_1_Nutritional_Status_Assessment_PCBA.csv"
I4_SOURCE_NAME = I4_CMP.name


def require_inputs() -> None:
    missing = [path for path in (BR_MASTER, I4_CMP, NHANES_ALL_CYCLES) if not path.is_file()]
    if missing:
        paths = ", ".join(path.relative_to(ROOT).as_posix() for path in missing)
        raise FileNotFoundError(f"Required read-only input file(s) not found: {paths}")


def numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def clean_text(value: object) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def join_unique(values: pd.Series | list[object]) -> str:
    unique = sorted({clean_text(value) for value in values if clean_text(value)})
    return "; ".join(unique)


def relative_path(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def load_bedrest() -> pd.DataFrame:
    frame = pd.read_excel(BR_MASTER, sheet_name="Master_Long")
    frame["Marker"] = frame["Inspiration4_Variable"].map(BR_VARIABLES)
    frame["Value_Numeric"] = numeric(frame["Value_Numeric"])
    frame["Subject_ID"] = frame["Subject_ID"].astype("string").str.strip()
    frame["Test_Phase"] = frame["Test_Phase"].astype("string").str.strip()
    original_dates = frame["Date"].astype("string").str.strip()
    parsed_dates = pd.to_datetime(original_dates, errors="coerce", format="mixed")
    frame["Date"] = parsed_dates.dt.strftime("%Y-%m-%d").astype("string")
    frame.loc[parsed_dates.isna(), "Date"] = original_dates[parsed_dates.isna()]
    return frame[
        frame["Marker"].notna()
        & frame["Subject_ID"].isin(BR_SUBJECTS)
        & frame["Test_Phase"].isin(BR_PHASES)
        & frame["Data_Level"].eq("subject_observation")
    ].copy()


def br_eligible_rows(frame: pd.DataFrame, marker: str) -> pd.DataFrame:
    rows = frame[frame["Marker"].eq(marker)].copy()
    rows = rows[rows["Value_Numeric"].notna()]
    urine = rows["Sample_Type"].astype("string").str.contains(
        "urine", case=False, na=False
    )
    rows = rows[~urine]
    if marker == "Calcium":
        unit = rows["Unit"].astype("string").str.strip().str.lower()
        raw_name = rows["Variable_Raw"].astype("string").str.lower()
        total_calcium_mg = unit.eq("mg/dl") & ~raw_name.str.contains(
            "ionized", na=False
        )
        rows = rows[total_calcium_mg]
    return rows


def event_count(frame: pd.DataFrame, date_column: str) -> int:
    dates = frame[date_column].dropna().astype(str).str.strip()
    dates = dates[dates.ne("") & dates.ne("<NA>")]
    return int(dates.nunique())


def unique_component_values(
    frame: pd.DataFrame,
    source_file: str,
    marker: str,
) -> dict[tuple[str, str, str], float]:
    subset = frame[
        frame["Source_File"].eq(source_file)
        & frame["Marker"].eq(marker)
        & frame["Value_Numeric"].notna()
    ]
    result: dict[tuple[str, str, str], float] = {}
    keys = ["Subject_ID", "Test_Phase", "Date"]
    for key, group in subset.groupby(keys, dropna=False, sort=False):
        values = group["Value_Numeric"].dropna().unique()
        if len(values) == 1:
            result[tuple(clean_text(value) for value in key)] = float(values[0])
    return result


def derive_bedrest(frame: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    protein_sources = {
        marker: unique_component_values(frame, BR_PROTEIN_SOURCE, marker)
        for marker in ("Albumin", "Total protein")
    }
    protein_keys = set(protein_sources["Albumin"]) & set(
        protein_sources["Total protein"]
    )
    for subject, phase, date in sorted(protein_keys):
        albumin = protein_sources["Albumin"][(subject, phase, date)]
        protein = protein_sources["Total protein"][(subject, phase, date)]
        globulin = protein - albumin
        common = {
            "Subject_ID": subject,
            "Phase": phase,
            "Date": date,
            "Source_Files": BR_PROTEIN_SOURCE,
            "Source_Variables": "Total Protein; Albumin",
            "Unit": "g/dL",
        }
        rows.append(
            {
                **common,
                "Marker": "Globulin",
                "Value": globulin,
                "Formula": "Total protein - albumin",
            }
        )
        if globulin != 0:
            rows.append(
                {
                    **common,
                    "Marker": "A/G ratio",
                    "Value": albumin / globulin,
                    "Formula": "Albumin / (total protein - albumin)",
                }
            )

    chemistry = {
        marker: unique_component_values(frame, BR_FLIGHT_CHEM_SOURCE, marker)
        for marker in ("BUN", "Creatinine")
    }
    chemistry_keys = set(chemistry["BUN"]) & set(chemistry["Creatinine"])
    for subject, phase, date in sorted(chemistry_keys):
        creatinine = chemistry["Creatinine"][(subject, phase, date)]
        if creatinine == 0:
            continue
        rows.append(
            {
                "Subject_ID": subject,
                "Phase": phase,
                "Date": date,
                "Marker": "BUN/Cr",
                "Value": chemistry["BUN"][(subject, phase, date)] / creatinine,
                "Source_Files": BR_FLIGHT_CHEM_SOURCE,
                "Source_Variables": "Blood urea nitrogen (BUN); Creatinine",
                "Unit": "ratio",
                "Formula": "BUN / creatinine",
            }
        )
    return pd.DataFrame(rows)


def load_inspiration4() -> pd.DataFrame:
    frame = pd.read_csv(I4_CMP, encoding="latin1", low_memory=False)
    frame["Marker"] = frame["ANALYTE"].astype("string").str.strip().map(I4_VARIABLES)
    frame["Value_Numeric"] = numeric(frame["VALUE"])
    frame["Subject_ID"] = frame["SUBJECT_ID"].astype("string").str.strip()
    frame["Timepoint"] = frame["timepoint"].astype("string").str.strip()
    phase_map = {
        timepoint: phase
        for phase, timepoints in I4_PHASE_TIMEPOINTS.items()
        for timepoint in timepoints
    }
    frame["Phase"] = frame["Timepoint"].map(phase_map)
    return frame[
        frame["Marker"].notna()
        & frame["Subject_ID"].isin(I4_SUBJECTS)
        & frame["Phase"].notna()
    ].copy()


def i4_value_map(frame: pd.DataFrame) -> dict[tuple[str, str, str], float]:
    result: dict[tuple[str, str, str], float] = {}
    for (subject, timepoint, marker), group in frame.groupby(
        ["Subject_ID", "Timepoint", "Marker"], sort=False
    ):
        values = group["Value_Numeric"].dropna()
        if not values.empty:
            result[(str(subject), str(timepoint), str(marker))] = float(values.iloc[0])
    return result


def i4_effective_value(
    values: dict[tuple[str, str, str], float],
    subject: str,
    timepoint: str,
    marker: str,
) -> tuple[float | None, str]:
    reported = values.get((subject, timepoint, marker))
    if reported is not None:
        return reported, "Source-reported value"
    if marker == "Globulin":
        albumin = values.get((subject, timepoint, "Albumin"))
        protein = values.get((subject, timepoint, "Total protein"))
        if albumin is not None and protein is not None:
            return protein - albumin, "Derived from same-timepoint source values"
    elif marker == "A/G ratio":
        albumin = values.get((subject, timepoint, "Albumin"))
        globulin, _ = i4_effective_value(values, subject, timepoint, "Globulin")
        if albumin is not None and globulin is not None and globulin != 0:
            return albumin / globulin, "Derived from same-timepoint source values"
    elif marker == "BUN/Cr":
        bun = values.get((subject, timepoint, "BUN"))
        creatinine = values.get((subject, timepoint, "Creatinine"))
        if bun is not None and creatinine not in (None, 0):
            return bun / creatinine, "Derived from same-timepoint source values"
    return None, "Not available; components are not imputed"


def prepare_nhanes(frame: pd.DataFrame) -> pd.DataFrame:
    result = pd.DataFrame(index=frame.index)
    result["SEQN"] = frame["SEQN"]
    result["nhanes_cycle"] = frame["nhanes_cycle"].astype("string")
    result["source_file"] = frame["source_file"].astype("string")
    for marker, primary in NHANES_PRIMARY.items():
        primary_values = numeric(frame[primary]) if primary in frame else pd.Series(
            np.nan, index=frame.index
        )
        secondary = NHANES_SECONDARY.get(marker)
        if secondary and secondary in frame:
            primary_values = primary_values.combine_first(numeric(frame[secondary]))
        result[marker] = primary_values
    result["Globulin"] = numeric(frame["LBXSGB"])
    result["A/G ratio"] = result["Albumin"] / result["Globulin"]
    result["BUN/Cr"] = result["BUN"] / result["Creatinine"]
    return result


def nhanes_cycle_coverage(frame: pd.DataFrame, values: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for cycle, indices in frame.groupby("nhanes_cycle", sort=True).groups.items():
        cycle_values = values.loc[indices]
        n_rows = len(indices)
        source_files = join_unique(frame.loc[indices, "source_file"])
        for marker in PANEL_MARKERS:
            observed = int(cycle_values[marker].notna().sum())
            rows.append(
                {
                    "Dataset": "NHANES BIOPRO",
                    "Record_Type": "NHANES_cycle_analyte",
                    "Subject_ID": "",
                    "Phase": "",
                    "NHANES_Cycle": str(cycle),
                    "Variable": marker,
                    "Panel_Component": (
                        "Directly measured" if marker in DIRECT_MARKERS else "Derived"
                    ),
                    "Availability_Basis": nhanes_availability_basis(marker),
                    "Expected_Observations": n_rows,
                    "Observed_Observations": observed,
                    "Coverage_Percent": percentage(observed, n_rows),
                    "Expected_Direct_Analytes": "",
                    "Available_Direct_Analytes": "",
                    "Direct_Coverage_Percent": "",
                    "Expected_Derived_Analytes": "",
                    "Available_Derived_Analytes": "",
                    "Derived_Coverage_Percent": "",
                    "Expected_Total_Analytes": "",
                    "Available_Total_Analytes": "",
                    "Total_Coverage_Percent": "",
                    "Missing_Analytes": "",
                    "Notes": f"Source file(s): {source_files}; no imputation.",
                }
            )
    return pd.DataFrame(rows)


def nhanes_availability_basis(marker: str) -> str:
    if marker == "Globulin":
        return "NHANES calculated field LBXSGB; completeness is source-field availability"
    if marker == "A/G ratio":
        return "Calculated as albumin / LBXSGB where both values are present"
    if marker == "BUN/Cr":
        return "Calculated as BUN / creatinine before SEQN first() collapse"
    if marker in NHANES_PRIMARY:
        primary = NHANES_PRIMARY[marker]
        secondary = NHANES_SECONDARY.get(marker)
        if secondary:
            return f"{primary}; {secondary} used only as a nonmissing fallback"
        return primary
    return "Not available"


def percentage(numerator: int, denominator: int) -> float | str:
    return round(100.0 * numerator / denominator, 3) if denominator else ""


def profile_rows(
    bedrest: pd.DataFrame,
    br_derived: pd.DataFrame,
    i4: pd.DataFrame,
    i4_values: dict[tuple[str, str, str], float],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    coverage_rows: list[dict[str, object]] = []
    draw_rows: list[dict[str, object]] = []
    phase_summaries: list[dict[str, object]] = []

    br_eligible = {
        marker: br_eligible_rows(bedrest, marker) for marker in DIRECT_MARKERS
    }
    for subject in BR_SUBJECTS:
        for phase in BR_PHASES:
            profile_direct: set[str] = set()
            profile_derived: set[str] = set()
            all_phase_dates: set[str] = set()
            for marker, eligible in br_eligible.items():
                subset = eligible[
                    eligible["Subject_ID"].eq(subject)
                    & eligible["Test_Phase"].eq(phase)
                ]
                if not subset.empty:
                    profile_direct.add(marker)
                    all_phase_dates.update(
                        date
                        for date in subset["Date"].dropna().astype(str)
                        if date and date != "<NA>"
                    )
            derived_profile = br_derived[
                br_derived["Subject_ID"].eq(subject)
                & br_derived["Phase"].eq(phase)
            ]
            profile_derived.update(derived_profile["Marker"].unique().tolist())
            for date in derived_profile["Date"].dropna().astype(str):
                if date and date != "<NA>":
                    all_phase_dates.add(date)

            add_profile_coverage(
                coverage_rows,
                "UTMB Bed Rest Campaign 1",
                subject,
                phase,
                len(all_phase_dates),
                profile_direct,
                profile_derived,
                "Observed dated source records; derived values use paired same-date components only.",
            )
            phase_summaries.append(
                {
                    "Dataset": "Bed Rest",
                    "Phase": phase,
                    "Expected_Direct_Analytes": len(DIRECT_MARKERS),
                    "Available_Direct_Analytes": len(profile_direct),
                    "Expected_Derived_Analytes": len(DERIVED_MARKERS),
                    "Available_Derived_Analytes": len(profile_derived),
                    "Participant_Phase_Profiles": 1,
                }
            )

            expected_draws = len(all_phase_dates)
            for marker in DIRECT_MARKERS:
                subset_all = bedrest[
                    bedrest["Subject_ID"].eq(subject)
                    & bedrest["Test_Phase"].eq(phase)
                    & bedrest["Marker"].eq(marker)
                ]
                eligible = br_eligible[marker]
                subset = eligible[
                    eligible["Subject_ID"].eq(subject)
                    & eligible["Test_Phase"].eq(phase)
                ]
                draw_rows.append(
                    br_draw_row(
                        subject,
                        phase,
                        marker,
                        subset_all,
                        subset,
                        expected_draws,
                    )
                )
            for marker in DERIVED_MARKERS:
                subset = derived_profile[derived_profile["Marker"].eq(marker)]
                draw_rows.append(
                    {
                        "Dataset": "UTMB Bed Rest Campaign 1",
                        "Subject_ID": subject,
                        "Phase": phase,
                        "Timepoint_or_Date": join_unique(subset["Date"]),
                        "Biomarker": marker,
                        "Panel_Component": "Derived",
                        "Source_File": join_unique(subset["Source_Files"]),
                        "Source_Variable": join_unique(subset["Source_Variables"]),
                        "Unit": UNITS[marker],
                        "Baseline_Source_Row_Count": "",
                        "Eligible_Source_Row_Count": len(subset),
                        "Source_Reported_Nonmissing_Count": 0,
                        "Computed_From_Components_Count": len(subset),
                        "Expected_Draw_Events": expected_draws,
                        "Observed_Draw_Events": event_count(subset, "Date"),
                        "Coverage_Percent": percentage(
                            event_count(subset, "Date"), expected_draws
                        ),
                        "ICP_mmol_L_Rows_Excluded": "",
                        "Ionized_Calcium_Rows_Kept_Separate": "",
                        "Count_Method": "One derived value per paired same-date record",
                        "Notes": "In-memory formula only; missing components are not filled.",
                    }
                )

    for subject in I4_SUBJECTS:
        for phase, timepoints in I4_PHASE_TIMEPOINTS.items():
            available_direct: set[str] = set()
            available_derived: set[str] = set()
            for marker in DIRECT_MARKERS:
                if any(
                    (subject, timepoint, marker) in i4_values
                    for timepoint in timepoints
                ):
                    available_direct.add(marker)
            for marker in DERIVED_MARKERS:
                if any(
                    i4_effective_value(i4_values, subject, timepoint, marker)[0]
                    is not None
                    for timepoint in timepoints
                ):
                    available_derived.add(marker)

            observed_phase_draws = {
                timepoint
                for timepoint in timepoints
                if any(
                    (subject, timepoint, marker) in i4_values
                    for marker in DIRECT_MARKERS
                )
            }
            add_profile_coverage(
                coverage_rows,
                "Inspiration4",
                subject,
                phase,
                len(observed_phase_draws),
                available_direct,
                available_derived,
                "Distinct scheduled CMP timepoints with observed values; derived markers use reported or component-derived values.",
            )
            phase_summaries.append(
                {
                    "Dataset": "Inspiration4",
                    "Phase": phase,
                    "Expected_Direct_Analytes": len(DIRECT_MARKERS),
                    "Available_Direct_Analytes": len(available_direct),
                    "Expected_Derived_Analytes": len(DERIVED_MARKERS),
                    "Available_Derived_Analytes": len(available_derived),
                    "Participant_Phase_Profiles": 1,
                }
            )

            subset_phase = i4[
                i4["Subject_ID"].eq(subject) & i4["Phase"].eq(phase)
            ]
            for marker in PANEL_MARKERS:
                marker_rows = subset_phase[subset_phase["Marker"].eq(marker)]
                if marker in DERIVED_MARKERS:
                    reported_count = int(marker_rows["Value_Numeric"].notna().sum())
                    computed_count = 0
                    observed_timepoints: list[str] = []
                    source_reported_timepoints: list[str] = []
                    computed_timepoints: list[str] = []
                    for timepoint in timepoints:
                        value, basis = i4_effective_value(
                            i4_values, subject, timepoint, marker
                        )
                        if value is not None:
                            observed_timepoints.append(timepoint)
                            if basis == "Source-reported value":
                                source_reported_timepoints.append(timepoint)
                            else:
                                computed_timepoints.append(timepoint)
                    computed_count = len(computed_timepoints)
                else:
                    reported_count = int(marker_rows["Value_Numeric"].notna().sum())
                    computed_count = 0
                    observed_timepoints = (
                        marker_rows.loc[
                            marker_rows["Value_Numeric"].notna(), "Timepoint"
                        ]
                        .dropna()
                        .astype(str)
                        .unique()
                        .tolist()
                    )
                    source_reported_timepoints = observed_timepoints
                    computed_timepoints = []
                source_rows = len(marker_rows)
                units = join_unique(marker_rows["UNITS"])
                draw_rows.append(
                    {
                        "Dataset": "Inspiration4",
                        "Subject_ID": subject,
                        "Phase": phase,
                        "Timepoint_or_Date": "; ".join(
                            sorted(set(observed_timepoints))
                        ),
                        "Biomarker": marker,
                        "Panel_Component": (
                            "Directly measured"
                            if marker in DIRECT_MARKERS
                            else "Derived"
                        ),
                        "Source_File": relative_path(I4_CMP),
                        "Source_Variable": join_unique(marker_rows["ANALYTE"]),
                        "Unit": units or UNITS[marker],
                        "Baseline_Source_Row_Count": source_rows,
                        "Eligible_Source_Row_Count": source_rows,
                        "Source_Reported_Nonmissing_Count": reported_count,
                        "Computed_From_Components_Count": computed_count,
                        "Expected_Draw_Events": len(timepoints),
                        "Observed_Draw_Events": len(observed_timepoints),
                        "Coverage_Percent": percentage(
                            len(observed_timepoints), len(timepoints)
                        ),
                        "ICP_mmol_L_Rows_Excluded": "",
                        "Ionized_Calcium_Rows_Kept_Separate": "",
                        "Count_Method": "Distinct scheduled timepoints, not assay-row totals",
                        "Notes": (
                            "Reported ratio may be recomputed from same-timepoint components when absent."
                            if marker == "BUN/Cr"
                            else "Missing source values remain missing."
                        ),
                    }
                )

    br_profiles = len(BR_SUBJECTS) * len(BR_PHASES)
    i4_profiles = len(I4_SUBJECTS) * len(I4_PHASE_TIMEPOINTS)
    return (
        pd.DataFrame(coverage_rows),
        pd.DataFrame(draw_rows),
        pd.DataFrame(phase_summaries),
    )


def add_profile_coverage(
    rows: list[dict[str, object]],
    dataset: str,
    subject: str,
    phase: str,
    observed_draw_events: int,
    direct_available: set[str],
    derived_available: set[str],
    notes: str,
) -> None:
    missing = [marker for marker in PANEL_MARKERS if marker not in direct_available | derived_available]
    total_available = len(direct_available) + len(derived_available)
    rows.append(
        {
            "Dataset": dataset,
            "Record_Type": "participant_phase_summary",
            "Subject_ID": subject,
            "Phase": phase,
            "NHANES_Cycle": "",
            "Variable": "",
            "Panel_Component": "14 directly measured + 3 derived",
            "Availability_Basis": "At least one observed value in phase; derived values require available components.",
            "Expected_Observations": "",
            "Observed_Observations": observed_draw_events,
            "Coverage_Percent": "",
            "Expected_Direct_Analytes": len(DIRECT_MARKERS),
            "Available_Direct_Analytes": len(direct_available),
            "Direct_Coverage_Percent": percentage(
                len(direct_available), len(DIRECT_MARKERS)
            ),
            "Expected_Derived_Analytes": len(DERIVED_MARKERS),
            "Available_Derived_Analytes": len(derived_available),
            "Derived_Coverage_Percent": percentage(
                len(derived_available), len(DERIVED_MARKERS)
            ),
            "Expected_Total_Analytes": len(PANEL_MARKERS),
            "Available_Total_Analytes": total_available,
            "Total_Coverage_Percent": percentage(
                total_available, len(PANEL_MARKERS)
            ),
            "Missing_Analytes": "; ".join(missing),
            "Notes": notes,
        }
    )


def br_draw_row(
    subject: str,
    phase: str,
    marker: str,
    all_rows: pd.DataFrame,
    eligible: pd.DataFrame,
    expected_draws: int,
) -> dict[str, object]:
    excluded_icp_mmol = 0
    separate_ionized = 0
    if marker == "Calcium":
        raw_name = all_rows["Variable_Raw"].astype("string").str.lower()
        units = all_rows["Unit"].astype("string").str.strip().str.lower()
        excluded_icp_mmol = int(
            (raw_name.str.contains("serum calcium \\(icp", na=False) & units.eq("mmol/l")).sum()
        )
        separate_ionized = int(
            raw_name.str.contains("ionized calcium", na=False).sum()
        )
    observed = event_count(eligible, "Date")
    return {
        "Dataset": "UTMB Bed Rest Campaign 1",
        "Subject_ID": subject,
        "Phase": phase,
        "Timepoint_or_Date": join_unique(eligible["Date"]),
        "Biomarker": marker,
        "Panel_Component": "Directly measured",
        "Source_File": join_unique(all_rows["Source_File"]),
        "Source_Variable": join_unique(all_rows["Variable_Raw"]),
        "Unit": join_unique(eligible["Unit"]) or "Unit not recorded in source",
        "Baseline_Source_Row_Count": len(all_rows),
        "Eligible_Source_Row_Count": len(eligible),
        "Source_Reported_Nonmissing_Count": len(eligible),
        "Computed_From_Components_Count": 0,
        "Expected_Draw_Events": expected_draws,
        "Observed_Draw_Events": observed,
        "Coverage_Percent": percentage(observed, expected_draws),
        "ICP_mmol_L_Rows_Excluded": excluded_icp_mmol,
        "Ionized_Calcium_Rows_Kept_Separate": separate_ionized,
        "Count_Method": "Unique participant-phase-date after source/unit eligibility; raw rows retained in count.",
        "Notes": (
            "Total calcium includes only mg/dL Flight Chem and ICP results; ICP mmol/L alternate-unit rows are excluded and ionized calcium is a separate analyte."
            if marker == "Calcium"
            else (
                "Multiple source rows on one participant-phase-date count as one dated observation."
                if len(all_rows) > event_count(eligible, "Date")
                else "Source rows are not imputed."
            )
        ),
    }


def build_coverage_table(
    cohort_coverage: pd.DataFrame,
    nhanes_coverage: pd.DataFrame,
) -> pd.DataFrame:
    columns = [
        "Dataset",
        "Record_Type",
        "Subject_ID",
        "Phase",
        "NHANES_Cycle",
        "Variable",
        "Panel_Component",
        "Availability_Basis",
        "Expected_Observations",
        "Observed_Observations",
        "Coverage_Percent",
        "Expected_Direct_Analytes",
        "Available_Direct_Analytes",
        "Direct_Coverage_Percent",
        "Expected_Derived_Analytes",
        "Available_Derived_Analytes",
        "Derived_Coverage_Percent",
        "Expected_Total_Analytes",
        "Available_Total_Analytes",
        "Total_Coverage_Percent",
        "Missing_Analytes",
        "Notes",
    ]
    return pd.concat(
        [cohort_coverage[columns], nhanes_coverage[columns]],
        ignore_index=True,
    )


def build_bun_creatinine_audit(
    bedrest: pd.DataFrame,
    i4: pd.DataFrame,
    nhanes: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, object]] = []
    br_chem = bedrest[
        bedrest["Source_File"].eq(BR_FLIGHT_CHEM_SOURCE)
        & bedrest["Marker"].isin(["BUN", "Creatinine"])
    ]
    br_wide = br_chem.pivot_table(
        index=["Subject_ID", "Test_Phase", "Date"],
        columns="Marker",
        values="Value_Numeric",
        aggfunc="first",
    ).reset_index()
    for record in br_wide.to_dict("records"):
        bun = record.get("BUN")
        creatinine = record.get("Creatinine")
        computed = (
            float(bun) / float(creatinine)
            if pd.notna(bun) and pd.notna(creatinine) and float(creatinine) != 0
            else np.nan
        )
        rows.append(
            {
                "Record_Type": "BedRest_draw",
                "Dataset": "UTMB Bed Rest Campaign 1",
                "Audit_Status": "derived_no_reported_ratio",
                "Subject_ID": record["Subject_ID"],
                "Phase": record["Test_Phase"],
                "Timepoint_or_Date": record["Date"],
                "NHANES_Cycle": "",
                "Source_Files": BR_FLIGHT_CHEM_SOURCE,
                "Source_BUN_Variable": "Blood urea nitrogen (BUN) mg/dL",
                "Source_Creatinine_Variable": "Creatinine mg/dL",
                "BUN_Value": bun,
                "Creatinine_Value": creatinine,
                "BUN_Observed": pd.notna(bun),
                "Creatinine_Observed": pd.notna(creatinine),
                "Reported_BUN_Cr_Ratio": np.nan,
                "Computed_BUN_Cr_Ratio": computed,
                "Relative_Difference_Percent": np.nan,
                "Difference_Over_1_Percent": "",
                "Reported_Ratio_Available": False,
                "Computed_Ratio_Available": pd.notna(computed),
                "Complete_17_Marker_Profile": "",
                "Source_Row_Count": 2,
                "Notes": "No ratio column in the selected Bed Rest source; ratio is derived only for paired same-date BUN and serum creatinine.",
            }
        )

    i4_wide = i4.pivot_table(
        index=["Subject_ID", "Phase", "Timepoint"],
        columns="ANALYTE",
        values="Value_Numeric",
        aggfunc="first",
    ).reset_index()
    for record in i4_wide.to_dict("records"):
        bun = record.get("UREA NITROGEN (BUN)")
        creatinine = record.get("CREATININE")
        reported = record.get("BUN/CREATININE RATIO")
        computed = (
            float(bun) / float(creatinine)
            if pd.notna(bun) and pd.notna(creatinine) and float(creatinine) != 0
            else np.nan
        )
        difference = (
            abs(float(reported) - computed) / abs(computed) * 100
            if pd.notna(reported) and pd.notna(computed) and computed != 0
            else np.nan
        )
        rows.append(
            {
                "Record_Type": "Inspiration4_timepoint",
                "Dataset": "Inspiration4",
                "Audit_Status": "",
                "Subject_ID": record["Subject_ID"],
                "Phase": record["Phase"],
                "Timepoint_or_Date": record["Timepoint"],
                "NHANES_Cycle": "",
                "Source_Files": relative_path(I4_CMP),
                "Source_BUN_Variable": "UREA NITROGEN (BUN)",
                "Source_Creatinine_Variable": "CREATININE",
                "BUN_Value": bun,
                "Creatinine_Value": creatinine,
                "BUN_Observed": pd.notna(bun),
                "Creatinine_Observed": pd.notna(creatinine),
                "Reported_BUN_Cr_Ratio": reported,
                "Computed_BUN_Cr_Ratio": computed,
                "Relative_Difference_Percent": difference,
                "Difference_Over_1_Percent": (
                    bool(difference > 1) if pd.notna(difference) else ""
                ),
                "Reported_Ratio_Available": pd.notna(reported),
                "Computed_Ratio_Available": pd.notna(computed),
                "Complete_17_Marker_Profile": "",
                "Source_Row_Count": 1,
                "Notes": "Source-reported (calc) ratio compared with same-timepoint BUN / creatinine; a missing ratio is not imputed.",
            }
        )

        rows[-1]["Audit_Status"] = ratio_audit_status(rows[-1])

    cohort_details = pd.DataFrame(rows)
    nhanes_summary, nhanes_mismatches = nhanes_ratio_audit(nhanes)
    cohort_summary = summarize_cohort_ratio_audit(cohort_details)
    summary = pd.concat([cohort_summary, nhanes_summary], ignore_index=True)
    details = pd.concat([cohort_details, nhanes_mismatches], ignore_index=True)
    return summary, details


def is_true(value: object) -> bool:
    return str(value).strip().lower() in {"true", "1"}


def ratio_audit_status(record: dict[str, object]) -> str:
    difference = record["Relative_Difference_Percent"]
    if record["Dataset"] == "NHANES BIOPRO":
        if pd.isna(difference):
            return "difference_unavailable"
        return (
            "difference_gt_1_percent"
            if float(difference) > 1
            else "difference_at_most_1_percent"
        )
    if not is_true(record["Computed_Ratio_Available"]):
        return "components_incomplete"
    if not is_true(record["Reported_Ratio_Available"]):
        return "derived_no_reported_ratio"
    if pd.isna(difference):
        return "reported_difference_unavailable"
    return (
        "reported_ratio_diff_gt_1_percent"
        if float(difference) > 1
        else "reported_ratio_within_1_percent"
    )


def summarize_cohort_ratio_audit(details: pd.DataFrame) -> pd.DataFrame:
    details = details.copy()
    details["Audit_Status"] = details.apply(
        lambda row: ratio_audit_status(row.to_dict()), axis=1
    )
    rows = []
    for (dataset, cycle, status), group in details.groupby(
        ["Dataset", "NHANES_Cycle", "Audit_Status"], dropna=False, sort=True
    ):
        differences = pd.to_numeric(
            group["Relative_Difference_Percent"], errors="coerce"
        ).dropna()
        rows.append(
            {
                "Dataset": dataset,
                "NHANES_Cycle": cycle,
                "Audit_Status": status,
                "Audit_Row_Count": len(group),
                "Source_Row_Count": pd.to_numeric(
                    group["Source_Row_Count"], errors="coerce"
                ).sum(),
                "Reported_Ratio_Count": sum(
                    is_true(value) for value in group["Reported_Ratio_Available"]
                ),
                "Derivable_Ratio_Count": sum(
                    is_true(value) for value in group["Computed_Ratio_Available"]
                ),
                "Mismatch_Over_1_Percent_Count": sum(
                    is_true(value) for value in group["Difference_Over_1_Percent"]
                ),
                "Relative_Difference_Min_Percent": differences.min(),
                "Relative_Difference_Median_Percent": differences.median(),
                "Relative_Difference_Max_Percent": differences.max(),
                "Complete_17_Marker_Profile_Count": 0,
            }
        )
    return pd.DataFrame(rows)


def nhanes_ratio_audit(
    raw: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    mapped = prepare_nhanes(raw)
    mapped["Ratio_Before_SEQN_First"] = mapped["BUN/Cr"]
    for marker in PANEL_MARKERS:
        mapped.loc[mapped[marker] <= 0, marker] = np.nan

    source_meta = raw.groupby("SEQN", sort=False).agg(
        Source_Cycle=("nhanes_cycle", "first"),
        Source_Files=("source_file", join_unique),
        Source_Row_Count=("SEQN", "size"),
    )
    collapsed = mapped.groupby("SEQN", as_index=False)[PANEL_MARKERS + ["Ratio_Before_SEQN_First"]].first()
    collapsed["Ratio_From_Collapsed_Components"] = (
        collapsed["BUN"] / collapsed["Creatinine"]
    )
    collapsed = collapsed.merge(source_meta, left_on="SEQN", right_index=True, how="left")
    denominator = collapsed["Ratio_From_Collapsed_Components"].abs()
    valid = (
        collapsed["Ratio_Before_SEQN_First"].notna()
        & denominator.notna()
        & denominator.ne(0)
    )
    collapsed["Relative_Difference_Percent"] = np.where(
        valid,
        (
            (collapsed["Ratio_Before_SEQN_First"] - collapsed["Ratio_From_Collapsed_Components"])
            .abs()
            / denominator
            * 100
        ),
        np.nan,
    )
    collapsed["Difference_Over_1_Percent"] = (
        collapsed["Relative_Difference_Percent"] > 1
    )
    collapsed["Complete_17_Marker_Profile"] = collapsed[PANEL_MARKERS].notna().all(axis=1)
    collapsed["Audit_Status"] = np.select(
        [
            collapsed["Relative_Difference_Percent"].isna(),
            collapsed["Difference_Over_1_Percent"],
        ],
        ["difference_unavailable", "difference_gt_1_percent"],
        default="difference_at_most_1_percent",
    )

    summary_rows = []
    cycle_groups = list(collapsed.groupby("Source_Cycle", dropna=False, sort=True))
    cycle_groups.append(("ALL_CYCLES", collapsed))
    for cycle, cycle_group in cycle_groups:
        for status, group in cycle_group.groupby("Audit_Status", sort=True):
            differences = group["Relative_Difference_Percent"].dropna()
            summary_rows.append(
                {
                    "Dataset": "NHANES BIOPRO",
                    "NHANES_Cycle": cycle,
                    "Audit_Status": status,
                    "Audit_Row_Count": len(group),
                    "Source_Row_Count": int(group["Source_Row_Count"].sum()),
                    "Reported_Ratio_Count": 0,
                    "Derivable_Ratio_Count": int(
                        group["Ratio_Before_SEQN_First"].notna().sum()
                    ),
                    "Mismatch_Over_1_Percent_Count": int(
                        group["Difference_Over_1_Percent"].sum()
                    ),
                    "Relative_Difference_Min_Percent": differences.min(),
                    "Relative_Difference_Median_Percent": differences.median(),
                    "Relative_Difference_Max_Percent": differences.max(),
                    "Complete_17_Marker_Profile_Count": int(
                        group["Complete_17_Marker_Profile"].sum()
                    ),
                }
            )

    mismatch_details = []
    for record in collapsed.loc[
        collapsed["Difference_Over_1_Percent"]
    ].to_dict("records"):
        mismatch_details.append(
            {
                "Record_Type": "NHANES_SEQN_mismatch",
                "Dataset": "NHANES BIOPRO",
                "Audit_Status": record["Audit_Status"],
                "Subject_ID": record["SEQN"],
                "Phase": "",
                "Timepoint_or_Date": "",
                "NHANES_Cycle": record["Source_Cycle"],
                "Source_Files": record["Source_Files"],
                "Source_BUN_Variable": "LBXSBU; LB2SBU fallback",
                "Source_Creatinine_Variable": "LBXSCR; LB2SCR fallback",
                "BUN_Value": record["BUN"],
                "Creatinine_Value": record["Creatinine"],
                "BUN_Observed": pd.notna(record["BUN"]),
                "Creatinine_Observed": pd.notna(record["Creatinine"]),
                "Reported_BUN_Cr_Ratio": np.nan,
                "Computed_BUN_Cr_Ratio": record["Ratio_Before_SEQN_First"],
                "Ratio_From_Collapsed_Components": record[
                    "Ratio_From_Collapsed_Components"
                ],
                "Relative_Difference_Percent": record[
                    "Relative_Difference_Percent"
                ],
                "Difference_Over_1_Percent": True,
                "Reported_Ratio_Available": False,
                "Computed_Ratio_Available": pd.notna(
                    record["Ratio_Before_SEQN_First"]
                ),
                "Complete_17_Marker_Profile": bool(
                    record["Complete_17_Marker_Profile"]
                ),
                "Source_Row_Count": record["Source_Row_Count"],
                "Notes": "Rowwise ratio differs from ratio of first-nonmissing collapsed BUN and creatinine.",
            }
        )
    return pd.DataFrame(summary_rows), pd.DataFrame(mismatch_details)


def source_unit_table(
    br: pd.DataFrame,
    i4: pd.DataFrame,
    nh_raw: pd.DataFrame,
    nh_values: pd.DataFrame,
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []

    for (marker, source, variable, unit, sample_type), group in br.groupby(
        ["Marker", "Source_File", "Variable_Raw", "Unit", "Sample_Type"],
        dropna=False,
        sort=True,
    ):
        is_urine = "urine" in clean_text(sample_type).lower() or "urinalysis" in clean_text(source).lower()
        excluded_note = ""
        if is_urine:
            excluded_note = "Excluded from serum chemistry coverage: urine source."
        elif marker == "Calcium" and "ionized" in clean_text(variable).lower():
            excluded_note = "Separate ionized calcium analyte; not total calcium."
        elif (
            marker == "Calcium"
            and "serum calcium (icp" in clean_text(variable).lower()
            and clean_text(unit).lower() == "mmol/l"
        ):
            excluded_note = "Alternate-unit ICP row excluded from total-calcium count to avoid duplicate representation."
        rows.append(
            source_row(
                "UTMB Bed Rest Campaign 1",
                marker,
                "Directly measured",
                f"data/raw/BR_UTMB/Campaign01/CRF/{source}",
                variable,
                clean_text(unit) or "Unit not recorded",
                len(group),
                int(group["Value_Numeric"].notna().sum()),
                "Excluded" if excluded_note else "Source observation",
                excluded_note
                or "Multiple source files may report the same participant/date; Table 2 retains raw rows and counts unique dates separately.",
            )
        )

    derived_bedrest = [
        (
            "Globulin",
            BR_PROTEIN_SOURCE,
            "Total Protein - Albumin",
            "g/dL",
            "Derived in memory from paired same-date measured inputs; no missing values are filled.",
        ),
        (
            "A/G ratio",
            BR_PROTEIN_SOURCE,
            "Albumin / (Total Protein - Albumin)",
            "ratio",
            "Derived in memory from paired same-date measured inputs; no missing values are filled.",
        ),
        (
            "BUN/Cr",
            BR_FLIGHT_CHEM_SOURCE,
            "Blood urea nitrogen (BUN) / Creatinine",
            "ratio",
            "Derived in memory from paired same-date Flight Chemistry inputs; no missing values are filled.",
        ),
    ]
    for marker, source, variable, unit, note in derived_bedrest:
        rows.append(
            source_row(
                "UTMB Bed Rest Campaign 1",
                marker,
                "Derived",
                f"data/raw/BR_UTMB/Campaign01/CRF/{source}",
                variable,
                unit,
                "",
                "",
                "Formula from source inputs",
                note,
            )
        )

    for (analyte, unit), group in i4.groupby(["ANALYTE", "UNITS"], dropna=False, sort=True):
        marker = I4_VARIABLES.get(clean_text(analyte).upper())
        if marker is None:
            continue
        rows.append(
            source_row(
                "Inspiration4",
                marker,
                "Directly measured" if marker in DIRECT_MARKERS else "Derived (source-reported)",
                relative_path(I4_CMP),
                analyte,
                clean_text(unit) or "Unit not recorded",
                len(group),
                int(numeric(group["VALUE"]).notna().sum()),
                "Source observation",
                (
                    "The raw CMP provides a unit; the derived value is also reported by the source."
                    if marker in DERIVED_MARKERS
                    else (
                        "Carbon dioxide is mmol/L in the raw CMP; output/Workbooks/Inspiration4_Master_Wide.csv does not retain unit metadata."
                        if marker == "Carbon dioxide"
                        else "Rows with blank VALUE remain missing."
                    )
                ),
            )
        )

    for (cycle, source), indices in nh_raw.groupby(
        ["nhanes_cycle", "source_file"], dropna=False, sort=True
    ).groups.items():
        for marker in DIRECT_MARKERS:
            column = NHANES_PRIMARY.get(marker)
            secondary = NHANES_SECONDARY.get(marker)
            codes = [code for code in (column, secondary) if code and code in nh_raw.columns]
            row_values = nh_values.loc[indices, marker]
            rows.append(
                source_row(
                    "NHANES BIOPRO",
                    marker,
                    "Directly measured",
                    f"data/raw/NHANES/biopro_xpt/{source}",
                    "; ".join(codes),
                    UNITS[marker],
                    len(indices),
                    int(row_values.notna().sum()),
                    "Source file contributing to combined CSV",
                    f"Cycle {cycle}; second-exam column is fallback only where main value is missing.",
                )
            )
        glob_values = numeric(nh_raw.loc[indices, "LBXSGB"])
        rows.append(
            source_row(
                "NHANES BIOPRO",
                "Globulin",
                "Derived (NHANES calculated source field)",
                f"data/raw/NHANES/biopro_xpt/{source}",
                "LBXSGB",
                "g/dL",
                len(indices),
                int(glob_values.notna().sum()),
                "Source-calculated field",
                f"Cycle {cycle}; LBXSGB is the calculated NHANES field used by the current loader.",
            )
        )
        for marker, formula in (
            ("Globulin", "LBXSTP - LBXSAL"),
            ("A/G ratio", "LBXSAL / LBXSGB"),
            ("BUN/Cr", "LBXSBU / LBXSCR"),
        ):
            values = nh_values.loc[indices, marker]
            rows.append(
                source_row(
                    "NHANES BIOPRO",
                    marker,
                    "Derived",
                    f"data/raw/NHANES/biopro_xpt/{source}",
                    formula,
                    UNITS[marker],
                    len(indices),
                    int(values.notna().sum()),
                    "Formula from source fields",
                    f"Cycle {cycle}; values are computed only when the component values are present.",
                )
            )

    return pd.DataFrame(rows)


def source_row(
    dataset: str,
    marker: str,
    component: str,
    source_file: str,
    source_variable: object,
    unit: str,
    source_rows: object,
    nonmissing: object,
    status: str,
    notes: str,
) -> dict[str, object]:
    return {
        "Dataset": dataset,
        "Analyte": marker,
        "Panel_Component": component,
        "Source_File": source_file,
        "Source_Variable": clean_text(source_variable),
        "Unit": unit,
        "Source_Row_Count": source_rows,
        "Nonmissing_Value_Count": nonmissing,
        "Source_Status": status,
        "Notes": notes,
    }


def build_figures(
    draw_table: pd.DataFrame,
    coverage: pd.DataFrame,
    phase_summary: pd.DataFrame,
) -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8,
            "axes.titlesize": 10,
            "axes.labelsize": 8,
            "xtick.labelsize": 7,
            "ytick.labelsize": 7,
            "legend.fontsize": 8,
            "figure.titlesize": 12,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "savefig.facecolor": "white",
            "figure.facecolor": "white",
        }
    )
    short_names = [
        "Alb",
        "ALP",
        "ALT",
        "AST",
        "TBil",
        "BUN",
        "Ca",
        "CO2",
        "Cl",
        "Cr",
        "Glu",
        "K",
        "TP",
        "Na",
        "Glob",
        "A/G",
        "BUN/Cr",
    ]
    fig, axes = plt.subplots(1, 2, figsize=(16, 8), layout="constrained")
    max_draws = max(1, int(draw_table["Expected_Draw_Events"].max()))
    image = None
    panels = [
        (
            axes[0],
            "UTMB Bed Rest Campaign 1",
            "Bed Rest (n=3 participants)",
            {"PRE_TEST": "Pre-BR", "IN_TEST": "In-BR", "POST_TEST": "Post-BR"},
        ),
        (
            axes[1],
            "Inspiration4",
            "Inspiration4 (n=4 participants)",
            {"Preflight": "Preflight", "Postflight": "Postflight"},
        ),
    ]
    for ax, dataset, title, phase_names in panels:
        subset = draw_table[
            draw_table["Dataset"].eq(dataset)
            & draw_table["Biomarker"].isin(PANEL_MARKERS)
        ]
        subjects = BR_SUBJECTS if dataset.startswith("UTMB") else I4_SUBJECTS
        phases = list(phase_names)
        profile_labels = [
            f"{subject} {phase_names[phase]}"
            for subject in subjects
            for phase in phases
        ]
        matrix = np.zeros((len(profile_labels), len(PANEL_MARKERS)), dtype=float)
        for row_idx, subject in enumerate(subjects):
            for phase_idx, phase in enumerate(phases):
                profile_idx = row_idx * len(phases) + phase_idx
                profile = subset[
                    subset["Subject_ID"].eq(subject) & subset["Phase"].eq(phase)
                ]
                by_marker = profile.set_index("Biomarker")["Observed_Draw_Events"]
                for marker_idx, marker in enumerate(PANEL_MARKERS):
                    if marker in by_marker.index:
                        matrix[profile_idx, marker_idx] = float(by_marker[marker])
        image = ax.imshow(
            matrix,
            aspect="auto",
            interpolation="nearest",
            cmap="viridis",
            vmin=0,
            vmax=max_draws,
        )
        ax.set_title(title, loc="left", fontweight="bold")
        ax.set_yticks(range(len(profile_labels)), profile_labels)
        ax.set_xticks(range(len(short_names)), short_names, rotation=60, ha="right")
        ax.set_xlabel("Analyte (draw events are dated observations/timepoints)")
        ax.set_ylabel("Participant x phase")
        for row_idx in range(matrix.shape[0]):
            for col_idx in range(matrix.shape[1]):
                color = "white" if matrix[row_idx, col_idx] <= max_draws / 2 else "black"
                ax.text(
                    col_idx,
                    row_idx,
                    f"{int(matrix[row_idx, col_idx])}",
                    ha="center",
                    va="center",
                    color=color,
                    fontsize=6.5,
                )
    fig.suptitle(
        "Observed draw events vary by participant, phase, and analyte\n"
        "Exploratory / post-submission - descriptive availability only; no imputation.",
        fontweight="bold",
    )
    if image is not None:
        colorbar = fig.colorbar(image, ax=axes, shrink=0.78, pad=0.02)
        colorbar.set_label("Unique dated observations per analyte (count)")
    fig.savefig(OUTPUT_DIR / "figure1_draws_by_subject_phase.png", dpi=300)
    plt.close(fig)

    summary = (
        draw_table.groupby(
            ["Dataset", "Phase", "Panel_Component"], as_index=False
        )
        .agg(
            Expected_Draw_Events=("Expected_Draw_Events", "sum"),
            Observed_Draw_Events=("Observed_Draw_Events", "sum"),
        )
    )
    phase_order = [
        ("UTMB Bed Rest Campaign 1", "PRE_TEST"),
        ("UTMB Bed Rest Campaign 1", "IN_TEST"),
        ("UTMB Bed Rest Campaign 1", "POST_TEST"),
        ("Inspiration4", "Preflight"),
        ("Inspiration4", "Postflight"),
    ]
    summary = summary.set_index(["Dataset", "Phase", "Panel_Component"])
    profiles = phase_summary.groupby(["Dataset", "Phase"])[
        "Participant_Phase_Profiles"
    ].sum()
    direct_rows = []
    derived_rows = []
    labels = []
    for dataset, phase in phase_order:
        profile_dataset = "Bed Rest" if dataset.startswith("UTMB") else dataset
        profile_summary = profiles.loc[(profile_dataset, phase)]
        label = "BR" if dataset.startswith("UTMB") else "I4"
        phase_label = {
            "PRE_TEST": "Pre-BR",
            "IN_TEST": "In-BR",
            "POST_TEST": "Post-BR",
        }.get(phase, phase)
        labels.append(f"{label} {phase_label}\n(n={int(profile_summary)})")
        for component, result in (
            ("Directly measured", direct_rows),
            ("Derived", derived_rows),
        ):
            key = (dataset, phase, component)
            if key in summary.index:
                record = summary.loc[key]
                result.append(
                    (
                        float(record["Observed_Draw_Events"]),
                        float(record["Expected_Draw_Events"]),
                    )
                )
            else:
                result.append((0.0, 0.0))
    direct_pct = np.array(
        [percentage(int(observed), int(expected)) for observed, expected in direct_rows],
        dtype=float,
    )
    derived_pct = np.array(
        [percentage(int(observed), int(expected)) for observed, expected in derived_rows],
        dtype=float,
    )
    x = np.arange(len(phase_order))
    width = 0.36
    fig, ax = plt.subplots(figsize=(11, 6), layout="constrained")
    direct_bars = ax.bar(
        x - width / 2,
        direct_pct,
        width,
        label="14 directly measured analytes",
        color="#0072B2",
        edgecolor="white",
        linewidth=0.6,
    )
    derived_bars = ax.bar(
        x + width / 2,
        derived_pct,
        width,
        label="3 derived analytes",
        color="#E69F00",
        edgecolor="white",
        linewidth=0.6,
    )
    ax.set_ylim(0, 112)
    ax.set_yticks(np.arange(0, 101, 20))
    ax.set_ylabel("Observed draw events / expected phase dates (%)")
    ax.set_xlabel("Cohort and phase (participant-phase n shown)")
    ax.set_xticks(x, labels)
    fig.legend(
        handles=[direct_bars, derived_bars],
        labels=["14 directly measured analytes", "3 derived analytes"],
        frameon=False,
        loc="outside lower center",
        ncol=2,
    )
    ax.grid(axis="y", color="#D9D9D9", linewidth=0.6, alpha=0.8)
    ax.set_axisbelow(True)
    for bars, pairs in (
        (
            direct_bars,
            direct_rows,
        ),
        (
            derived_bars,
            derived_rows,
        ),
    ):
        for bar, (value, denominator) in zip(bars, pairs):
            ax.annotate(
                f"{int(value)}/{int(denominator)}",
                (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                xytext=(0, 3),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7,
            )
    fig.suptitle(
        "Draw-event coverage differs by phase and panel component\n"
        "Exploratory / post-submission - derived values require observed components; no imputation.",
        fontsize=11,
        fontweight="bold",
    )
    fig.savefig(OUTPUT_DIR / "figure2_coverage_summary.png", dpi=300)
    plt.close(fig)


def build_source_rows(
    bedrest: pd.DataFrame,
    i4: pd.DataFrame,
    nh_raw: pd.DataFrame,
    nh_values: pd.DataFrame,
) -> pd.DataFrame:
    result = source_unit_table(bedrest, i4, nh_raw, nh_values)
    return result.sort_values(
        ["Dataset", "Analyte", "Source_File", "Source_Variable"],
        kind="stable",
        na_position="last",
    ).reset_index(drop=True)


def main() -> None:
    require_inputs()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    bedrest = load_bedrest()
    br_derived = derive_bedrest(bedrest)
    i4 = load_inspiration4()
    i4_values = i4_value_map(i4)
    nh_raw = pd.read_csv(NHANES_ALL_CYCLES, low_memory=False)
    nh_values = prepare_nhanes(nh_raw)

    cohort_coverage, draws, phase_summary = profile_rows(
        bedrest, br_derived, i4, i4_values
    )
    nh_coverage = nhanes_cycle_coverage(nh_raw, nh_values)
    coverage = build_coverage_table(cohort_coverage, nh_coverage)
    ratio_summary, ratio_details = build_bun_creatinine_audit(
        bedrest, i4, nh_raw
    )
    sources = build_source_rows(bedrest, i4, nh_raw, nh_values)

    outputs = {
        "table1_coverage_by_participant_phase.csv": coverage,
        "table2_draws_per_phase.csv": draws,
        "table3_bun_creatinine_ratio_audit.csv": ratio_summary,
        "table3b_bun_creatinine_mismatches_and_crew_rows.csv": ratio_details,
        "table4_sources_and_units_per_analyte.csv": sources,
    }
    for filename, frame in outputs.items():
        frame.to_csv(OUTPUT_DIR / filename, index=False, encoding="utf-8-sig")

    build_figures(draws, coverage, phase_summary)

    nh_summary = ratio_summary[
        ratio_summary["Dataset"].eq("NHANES BIOPRO")
        & ratio_summary["NHANES_Cycle"].eq("ALL_CYCLES")
    ]
    print(f"Output directory: {relative_path(OUTPUT_DIR)}")
    for filename, frame in outputs.items():
        print(f"{filename}: {len(frame):,} rows")
    print(
        "NHANES per-SEQN ratio audit: "
        f"{int(nh_summary['Mismatch_Over_1_Percent_Count'].sum()):,} profiles >1%; "
        f"{int(nh_summary['Complete_17_Marker_Profile_Count'].sum()):,} complete-case profiles; "
        f"{int(ratio_details['Record_Type'].eq('NHANES_SEQN_mismatch').sum()):,} detail rows"
    )
    print("Figures: figure1_draws_by_subject_phase.png; figure2_coverage_summary.png")


if __name__ == "__main__":
    main()
