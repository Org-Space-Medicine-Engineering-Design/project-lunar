#!/usr/bin/env python3
"""Reproduce BSA reference, covariance, MCD, bootstrap, and within-person checks."""

from __future__ import annotations

import sys
import warnings
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy
from scipy.linalg import pinvh
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from sklearn.covariance import MinCovDet
import sklearn


ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "output" / "exploratory" / "bsa_sensitivity"
NHANES_PATH = ROOT / "output" / "Workbooks" / "nhanes_biopro_all_cycles_combined.csv"
I4_PATH = ROOT / "output" / "Workbooks" / "Inspiration4_Master_Wide.csv"
BEDREST_FLIGHT_CHEM_PATH = (
    ROOT
    / "data"
    / "raw"
    / "BR_UTMB"
    / "Campaign01"
    / "CRF"
    / "MR010G_Campaign_1_Flight_Chem_Profile.csv"
)
BEDREST_OTHER_PATH = (
    ROOT / "data" / "raw" / "BR_UTMB" / "Campaign01" / "CRF" / "MR010G_Campaign_1_Other.csv"
)

SEED = 42
N_ITERATIONS = 1000
ANALYSIS_LABEL = "Exploratory / post-submission"
PALETTE = {
    "blue": "#0072B2",
    "orange": "#E69F00",
    "bluish_green": "#009E73",
    "vermillion": "#D55E00",
    "sky_blue": "#56B4E9",
    "purple": "#CC79A7",
    "gray": "#666666",
}
PLOT_STYLE = {
    "font.family": "DejaVu Sans",
    "font.size": 8,
    "axes.labelsize": 8,
    "axes.titlesize": 9,
    "axes.titleweight": "semibold",
    "figure.titlesize": 11,
    "figure.titleweight": "bold",
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "legend.fontsize": 7.5,
    "axes.linewidth": 0.7,
    "xtick.major.width": 0.7,
    "ytick.major.width": 0.7,
    "savefig.facecolor": "white",
}
plt.rcParams.update(PLOT_STYLE)
REFERENCE_EXAM_TYPES = {"main", "main_pre_pandemic"}
DERIVED_VARIABLES = ["GLOBULIN", "ALBUMIN/GLOBULIN RATIO", "BUN/CREATININE RATIO"]
DIRECT_VARIABLES = [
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
]
PANEL_14 = DIRECT_VARIABLES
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
PANELS = {"14 measured": PANEL_14, "17 comparator": PANEL_17}
LOG_VARIABLES = {
    "ALKALINE PHOSPHATASE",
    "ALT",
    "AST",
    "BILIRUBIN; TOTAL",
    "CREATININE",
    "GLUCOSE",
    "BUN",
    "BUN/CREATININE RATIO",
}

NHANES_COLUMNS = {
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
NHANES_ALIASES = {
    "ALKALINE PHOSPHATASE": ["LBDSAPSI"],
    "BILIRUBIN; TOTAL": ["LBDSTB"],
    "CREATININE": ["LBDSCR"],
}
NHANES_REPEAT_COLUMNS = {
    "ALBUMIN": ("LBXSAL", "LB2SAL"),
    "ALKALINE PHOSPHATASE": ("LBDSAPSI", "LB2SAPSI"),
    "ALT": ("LBXSATSI", "LB2SATSI"),
    "AST": ("LBXSASSI", "LB2SASSI"),
    "BILIRUBIN; TOTAL": ("LBDSTB", "LB2STB"),
    "CALCIUM": ("LBXSCA", "LB2SCA"),
    "CARBON DIOXIDE": ("LBXSC3SI", "LB2SC3SI"),
    "CHLORIDE": ("LBXSCLSI", "LB2SCLSI"),
    "CREATININE": ("LBDSCR", "LB2SCR"),
    "GLUCOSE": ("LBXSGL", "LB2SGL"),
    "POTASSIUM": ("LBXSKSI", "LB2SKSI"),
    "PROTEIN; TOTAL": ("LBXSTP", "LB2STP"),
    "SODIUM": ("LBXSNASI", "LB2SNASI"),
    "BUN": ("LBXSBU", "LB2SBU"),
}
I4_COLUMNS = {
    "ALBUMIN": "CMP__ALBUMIN",
    "ALKALINE PHOSPHATASE": "CMP__ALKALINE PHOSPHATASE",
    "ALT": "CMP__ALT",
    "AST": "CMP__AST",
    "BILIRUBIN; TOTAL": "CMP__BILIRUBIN; TOTAL",
    "CALCIUM": "CMP__CALCIUM",
    "CARBON DIOXIDE": "CMP__CARBON DIOXIDE",
    "CHLORIDE": "CMP__CHLORIDE",
    "CREATININE": "CMP__CREATININE",
    "GLUCOSE": "CMP__GLUCOSE",
    "POTASSIUM": "CMP__POTASSIUM",
    "PROTEIN; TOTAL": "CMP__PROTEIN; TOTAL",
    "SODIUM": "CMP__SODIUM",
    "BUN": "CMP__UREA NITROGEN (BUN)",
}
BEDREST_FLIGHT_COLUMNS = {
    "ALKALINE PHOSPHATASE": "Alkaline phosphatase (ALP) U/L",
    "ALT": "Alanine aminotransferase (ALT) U/L",
    "AST": "Aspartate aminotransferase (AST) U/L",
    "BILIRUBIN; TOTAL": "Total bilirubin mg/dL",
    "CALCIUM": "Calcium mg/dL",
    "CARBON DIOXIDE": "Carbon dioxide mmol/L",
    "CHLORIDE": "Chloride mmol/L",
    "CREATININE": "Creatinine mg/dL",
    "GLUCOSE": "Glucose mg/dL",
    "POTASSIUM": "Potassium mmol/L",
    "PROTEIN; TOTAL": "Total protein g/dL",
    "SODIUM": "Sodium mmol/L",
    "BUN": "Blood urea nitrogen (BUN) mg/dL",
}
PRE_TIMEPOINTS = {"L-92", "L-44", "L-3"}
POST_TIMEPOINTS = {"R+1", "R+45", "R+82", "R+194"}


def require_columns(frame: pd.DataFrame, columns: list[str], source: str) -> None:
    missing = sorted(set(columns) - set(frame.columns))
    if missing:
        raise ValueError(f"{source} is missing required columns: {missing}")


def numeric_series(values: pd.Series) -> pd.Series:
    text = values.astype("string").str.strip()
    censored = text.str.match(r"^[<>]", na=False)
    number = pd.to_numeric(
        text.str.extract(r"^\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)", expand=False),
        errors="coerce",
    )
    return number.mask(censored)


def add_derived_variables(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    result["GLOBULIN"] = result["PROTEIN; TOTAL"] - result["ALBUMIN"]
    result["ALBUMIN/GLOBULIN RATIO"] = result["ALBUMIN"] / result["GLOBULIN"].replace(0, np.nan)
    result["BUN/CREATININE RATIO"] = result["BUN"] / result["CREATININE"].replace(0, np.nan)
    return result


def load_nhanes(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path, low_memory=False)
    require_columns(
        raw,
        [
            "SEQN",
            "nhanes_cycle",
            "source_file",
            "exam_type",
            *NHANES_COLUMNS.values(),
            *(column for aliases in NHANES_ALIASES.values() for column in aliases),
        ],
        str(path.relative_to(ROOT)),
    )
    main = raw.loc[raw["exam_type"].astype("string").str.lower().isin(REFERENCE_EXAM_TYPES)].copy()
    if main.empty:
        raise ValueError("The combined NHANES file has no rows identified as main exams.")
    for variable, column in NHANES_COLUMNS.items():
        values = pd.to_numeric(main[column], errors="coerce")
        for alias in NHANES_ALIASES.get(variable, []):
            values = values.combine_first(pd.to_numeric(main[alias], errors="coerce"))
        main[variable] = values
    values = add_derived_variables(main[[*DIRECT_VARIABLES, "GLOBULIN"]])
    metadata = main[["SEQN", "nhanes_cycle", "source_file", "exam_type"]].copy()
    metadata = metadata.rename(columns={"nhanes_cycle": "NHANES_Cycle", "source_file": "Source_File"})
    return pd.concat([metadata.reset_index(drop=True), values.reset_index(drop=True)], axis=1)


def transform_values(values: pd.DataFrame, panel: list[str]) -> pd.DataFrame:
    transformed = values[panel].astype(float).copy()
    for variable in LOG_VARIABLES.intersection(panel):
        transformed[variable] = np.log(transformed[variable])
    return transformed


def complete_panel(
    frame: pd.DataFrame, panel: list[str]
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    values = frame[panel].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    for variable in LOG_VARIABLES.intersection(panel):
        values.loc[values[variable] <= 0, variable] = np.nan
    mask = values.notna().all(axis=1)
    return values.loc[mask].copy(), frame.loc[mask].copy(), mask


def standardize_reference(values: pd.DataFrame, panel: list[str]):
    transformed = transform_values(values, panel)
    center = transformed.mean(axis=0)
    scale = transformed.std(axis=0, ddof=1)
    if scale.isna().any() or scale.eq(0).any():
        bad = scale.index[scale.isna() | scale.eq(0)].tolist()
        raise ValueError(f"Cannot standardize constant or unavailable variables: {bad}")
    standardized = (transformed - center) / scale
    return standardized.to_numpy(dtype=float), center, scale


def standardize_profiles(values: pd.DataFrame, panel: list[str], center, scale):
    transformed = transform_values(values, panel)
    return ((transformed - center) / scale).to_numpy(dtype=float)


def covariance_summary(standardized: np.ndarray) -> tuple[np.ndarray, dict]:
    if standardized.shape[0] < 2:
        raise ValueError("At least two complete NHANES rows are required to estimate covariance.")
    covariance = np.cov(standardized, rowvar=False, ddof=1)
    eigenvalues = np.linalg.eigvalsh(covariance)
    condition = float(np.linalg.cond(covariance))
    summary = {
        "Reference_N": int(standardized.shape[0]),
        "Condition_Number": condition,
        "Minimum_Eigenvalue": float(eigenvalues.min()),
        "Maximum_Eigenvalue": float(eigenvalues.max()),
        "Covariance_Rank": int(np.linalg.matrix_rank(covariance)),
        "Precision_Method": "symmetric Moore-Penrose pseudoinverse",
    }
    return covariance, summary


def distances(values: np.ndarray, center: np.ndarray, covariance: np.ndarray) -> np.ndarray:
    precision = pinvh(covariance)
    centered = values - center
    squared = np.einsum("ij,jk,ik->i", centered, precision, centered)
    return np.sqrt(np.maximum(squared, 0.0))


def empirical_percentiles(reference_distances: np.ndarray, scores: np.ndarray) -> np.ndarray:
    sorted_reference = np.sort(reference_distances)
    return np.searchsorted(sorted_reference, scores, side="left") / len(sorted_reference) * 100.0


def read_i4_profiles(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path, low_memory=False)
    require_columns(raw, ["Subject_ID", "Timepoint", *I4_COLUMNS.values()], str(path.relative_to(ROOT)))
    raw["Analysis_Phase"] = raw["Timepoint"].map(
        {timepoint: "Preflight" for timepoint in PRE_TIMEPOINTS}
        | {timepoint: "Postflight" for timepoint in POST_TIMEPOINTS}
    )
    selected = raw.dropna(subset=["Analysis_Phase"]).copy()
    for variable, column in I4_COLUMNS.items():
        selected[variable] = pd.to_numeric(selected[column], errors="coerce")
    grouped = selected.groupby(["Subject_ID", "Analysis_Phase"], as_index=False)[DIRECT_VARIABLES].mean()
    counts = (
        selected.groupby(["Subject_ID", "Analysis_Phase"])
        .size()
        .rename("N_Raw_Samples")
        .reset_index()
    )
    return add_derived_variables(grouped.merge(counts, on=["Subject_ID", "Analysis_Phase"], validate="one_to_one")).assign(
        Dataset="Inspiration4",
        Calcium_Source="CMP total calcium (mg/dL)",
    )


def read_bedrest_profiles(flight_path: Path, other_path: Path):
    flight = pd.read_csv(flight_path)
    other = pd.read_csv(other_path)
    keys = ["Subject", "Date", "Test_Phase", "BR_Day"]
    require_columns(
        flight,
        [*keys, *BEDREST_FLIGHT_COLUMNS.values()],
        str(flight_path.relative_to(ROOT)),
    )
    require_columns(other, [*keys, "Albumin g/dL"], str(other_path.relative_to(ROOT)))
    flight = flight[[*keys, *BEDREST_FLIGHT_COLUMNS.values()]].copy()
    other = other[[*keys, "Albumin g/dL"]].copy()
    for variable, column in BEDREST_FLIGHT_COLUMNS.items():
        flight[variable] = numeric_series(flight[column])
    other["ALBUMIN"] = numeric_series(other["Albumin g/dL"])
    flight = flight[[*keys, *BEDREST_FLIGHT_COLUMNS.keys()]]
    other = other[[*keys, "ALBUMIN"]]
    for frame in (flight, other):
        for key in ["Subject", "Date", "Test_Phase"]:
            frame[key] = frame[key].astype("string").str.strip()
        frame["BR_Day"] = pd.to_numeric(frame["BR_Day"], errors="coerce")
    merged = flight.merge(
        other,
        on=keys,
        how="outer",
        validate="one_to_one",
        indicator=True,
    )
    phase_map = {"PRE_TEST": "Pre-BR", "IN_TEST": "In-BR", "POST_TEST": "Post-BR"}
    merged["Analysis_Phase"] = merged["Test_Phase"].map(phase_map)
    selected = merged.dropna(subset=["Analysis_Phase"]).copy()
    means = selected.groupby(["Subject", "Analysis_Phase"], as_index=False)[DIRECT_VARIABLES].mean()
    counts = (
        selected.groupby(["Subject", "Analysis_Phase"])
        .size()
        .rename("N_Raw_Samples")
        .reset_index()
    )
    profiles = means.merge(counts, on=["Subject", "Analysis_Phase"], validate="one_to_one")
    profiles = profiles.rename(columns={"Subject": "Subject_ID"})
    profiles = add_derived_variables(profiles).assign(
        Dataset="Bed Rest",
        Calcium_Source="MR010G Flight Chem total calcium (mg/dL) only",
    )
    merge_audit = (
        merged["_merge"]
        .value_counts()
        .reindex(["both", "left_only", "right_only"], fill_value=0)
        .rename_axis("Join_Status")
        .reset_index(name="N_Rows")
    )
    return profiles, merge_audit


def make_cycle_audit(nhanes_raw: pd.DataFrame) -> pd.DataFrame:
    audit = (
        nhanes_raw.groupby(["nhanes_cycle", "source_file", "exam_type"], dropna=False)
        .agg(Rows=("SEQN", "size"), Unique_SEQN=("SEQN", "nunique"))
        .reset_index()
        .rename(columns={"nhanes_cycle": "NHANES_Cycle", "source_file": "Source_File", "exam_type": "Exam_Type"})
    )
    return audit.sort_values(["NHANES_Cycle", "Exam_Type", "Source_File"]).reset_index(drop=True)


def duplicate_cycle_check(nhanes_raw: pd.DataFrame) -> pd.DataFrame:
    direct_columns = [NHANES_COLUMNS[variable] for variable in DIRECT_VARIABLES]
    j_rows = nhanes_raw.loc[
        nhanes_raw["source_file"].eq("BIOPRO_J.xpt")
        & nhanes_raw["exam_type"].astype("string").str.lower().isin(REFERENCE_EXAM_TYPES),
        direct_columns + ["SEQN"],
    ]
    p_rows = nhanes_raw.loc[
        nhanes_raw["source_file"].eq("P_BIOPRO.xpt")
        & nhanes_raw["exam_type"].astype("string").str.lower().isin(REFERENCE_EXAM_TYPES),
        direct_columns + ["SEQN"],
    ]
    j_complete = j_rows.dropna(subset=direct_columns)
    p_complete = p_rows.dropna(subset=direct_columns)
    j_signatures = {tuple(row) for row in j_complete[direct_columns].to_numpy(dtype=float)}
    p_signatures = [tuple(row) for row in p_complete[direct_columns].to_numpy(dtype=float)]
    exact_matches = sum(signature in j_signatures for signature in p_signatures)
    seqn_overlap = set(j_rows["SEQN"].dropna()).intersection(p_rows["SEQN"].dropna())
    return pd.DataFrame(
        [
            {
                "Cycle_A": "2017-2018",
                "Source_A": "BIOPRO_J.xpt",
                "Cycle_B": "2017-March 2020",
                "Source_B": "P_BIOPRO.xpt",
                "Compared_Fields": "14 directly measured chemistry values; exact numeric vector",
                "Rows_A": len(j_rows),
                "Complete_14_Rows_A": len(j_complete),
                "Rows_B": len(p_rows),
                "Complete_14_Rows_B": len(p_complete),
                "Exact_Matching_Complete_14_Vectors_In_B": exact_matches,
                "Overlapping_SEQN_Identifiers": len(seqn_overlap),
                "Interpretation": (
                    "Exact complete chemistry vectors recur with reissued SEQN identifiers; "
                    "drop BIOPRO_J.xpt for the primary reference, retaining P_BIOPRO.xpt."
                ),
            }
        ]
    )


def reference_availability(nhanes_raw: pd.DataFrame, overlap_path: Path) -> pd.DataFrame:
    demo_b = ROOT / "data" / "raw" / "NHANES" / "first_pull_xpt" / "DEMO_B.xpt"
    p_demo = ROOT / "data" / "raw" / "NHANES" / "first_pull_xpt" / "P_DEMO.xpt"
    l40_main = ROOT / "data" / "raw" / "NHANES" / "biopro_xpt" / "L40_B.xpt"
    l40_repeat = ROOT / "data" / "raw" / "NHANES" / "biopro_xpt" / "L40_2_B.xpt"

    def file_record(path: Path, source: str, columns: set[str]) -> dict:
        exists = path.exists()
        size = path.stat().st_size if exists else 0
        prefix = b""
        if exists:
            with path.open("rb") as stream:
                prefix = stream.read(100)
        pointer = prefix.startswith(b"version https://git-lfs.github.com/spec/v1")
        return {
            "Source": source,
            "Exists": exists,
            "Bytes": size,
            "Git_LFS_Pointer_Not_Data": pointer,
            "RIDAGEYR_Available": "RIDAGEYR" in columns,
            "RIDEXPRG_Available": "RIDEXPRG" in columns,
            "Interpretation": (
                "Git LFS pointer only; source contents are not locally available."
                if pointer
                else "File absent."
                if not exists
                else "Inspectable file; demographic columns are not encoded in this source."
            ),
        }

    combined_columns = set(nhanes_raw.columns)
    overlap_columns = set(pd.read_csv(overlap_path, nrows=0).columns)
    return pd.DataFrame(
        [
            file_record(NHANES_PATH, "output/Workbooks/nhanes_biopro_all_cycles_combined.csv", combined_columns),
            file_record(overlap_path, "output/Workbooks/LUNAR_NHANES_OVERLAP_Data_Wide_v2.csv", overlap_columns),
            file_record(demo_b, "data/raw/NHANES/first_pull_xpt/DEMO_B.xpt (2001-2002)", set()),
            file_record(p_demo, "data/raw/NHANES/first_pull_xpt/P_DEMO.xpt (2017-March 2020)", set()),
            file_record(l40_main, "data/raw/NHANES/biopro_xpt/L40_B.xpt (2001-2002)", set()),
            file_record(l40_repeat, "data/raw/NHANES/biopro_xpt/L40_2_B.xpt (2001-2002)", set()),
        ]
    )


def repeat_pair_analysis(nhanes_raw: pd.DataFrame):
    cycle = nhanes_raw["nhanes_cycle"].astype("string").eq("2001-2002")
    main = nhanes_raw.loc[cycle & nhanes_raw["source_file"].eq("L40_B.xpt")].copy()
    repeat = nhanes_raw.loc[cycle & nhanes_raw["source_file"].eq("L40_2_B.xpt")].copy()
    first_columns = [column[0] for column in NHANES_REPEAT_COLUMNS.values()]
    second_columns = [column[1] for column in NHANES_REPEAT_COLUMNS.values()]
    require_columns(main, ["SEQN", *first_columns], "2001-2002 L40_B.xpt rows in combined CSV")
    require_columns(repeat, ["SEQN", *second_columns], "2001-2002 L40_2_B.xpt rows in combined CSV")
    pairs = main[["SEQN", *first_columns]].merge(
        repeat[["SEQN", *second_columns]],
        on="SEQN",
        how="inner",
        validate="one_to_one",
        suffixes=("_first", "_second"),
    )
    pair_values = pd.DataFrame(index=pairs.index)
    pair_deltas = pd.DataFrame(index=pairs.index)
    audit_rows = []
    for variable, (first_column, second_column) in NHANES_REPEAT_COLUMNS.items():
        first = pd.to_numeric(pairs[first_column], errors="coerce")
        second = pd.to_numeric(pairs[second_column], errors="coerce")
        pair_values[variable] = first
        pair_deltas[variable] = second - first
        audit_rows.append(
            {
                "Variable": variable,
                "First_Exam_Field": first_column,
                "Second_Exam_Field": second_column,
                "N_Matched_SEQN": len(pairs),
                "N_First_Exam_Nonmissing": int(first.notna().sum()),
                "N_Second_Exam_Nonmissing": int(second.notna().sum()),
                "N_Paired_Nonmissing": int((first.notna() & second.notna()).sum()),
            }
        )
    complete = pair_values.notna().all(axis=1) & pair_deltas.notna().all(axis=1)
    complete_deltas = pair_deltas.loc[complete].to_numpy(dtype=float)
    if len(complete_deltas) < 2:
        raise ValueError("Fewer than two complete 2001-2002 repeat pairs are available.")
    delta_center = complete_deltas.mean(axis=0)
    delta_covariance = np.cov(complete_deltas, rowvar=False, ddof=1)
    null_distances = distances(complete_deltas, delta_center, delta_covariance)
    pair_audit = pd.DataFrame(audit_rows)
    pair_audit["N_Complete_14_Pairs"] = int(complete.sum())
    pair_audit["N_Second_Exam_Rows"] = len(repeat)
    pair_audit["Second_Exam_Columns"] = "LB2*"
    return pair_audit, delta_covariance, null_distances, len(repeat), len(pairs)


def reference_distance_and_mcd(
    profiles: pd.DataFrame, reference: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    output_rows = []
    warning_rows = []
    for panel_name, panel in PANELS.items():
        ref_values, ref_metadata, _ = complete_panel(reference, panel)
        ref_z, center, scale = standardize_reference(ref_values, panel)
        covariance, stats = covariance_summary(ref_z)
        classical_reference = distances(ref_z, np.zeros(len(panel)), covariance)
        stats.update(
            {
                "Reference_Scenario": "duplicate_adjusted_drop_2017-2018",
                "Panel": panel_name,
                "Panel_Size": len(panel),
                "Classical_Reference_Median": float(np.median(classical_reference)),
                "Classical_Reference_P95": float(np.quantile(classical_reference, 0.95)),
                "Classical_Reference_P99": float(np.quantile(classical_reference, 0.99)),
            }
        )
        output_rows.append(stats)

        sample_values, sample_metadata, _ = complete_panel(profiles, panel)
        sample_z = standardize_profiles(sample_values, panel, center, scale)
        estimators = [
            ("Classical covariance", None),
            ("MinCovDet default support_fraction", "default"),
            ("MinCovDet support_fraction=0.9", 0.9),
        ]
        classical_sample = distances(sample_z, np.zeros(len(panel)), covariance)
        classical_reference_distances = classical_reference
        for estimator_name, support_fraction in estimators:
            if estimator_name == "Classical covariance":
                reference_distances = classical_reference_distances
                sample_distances = classical_sample
                support_used = np.nan
                warning_count = 0
                warning_types = ""
            else:
                requested_support = None if support_fraction == "default" else support_fraction
                with warnings.catch_warnings(record=True) as captured:
                    warnings.simplefilter("always")
                    model = MinCovDet(support_fraction=requested_support, random_state=SEED).fit(ref_z)
                warning_counts = Counter()
                for item in captured:
                    message = str(item.message)
                    if "Determinant has increased" in message:
                        key = "RuntimeWarning: FastMCD determinant increased"
                    elif "not full rank" in message:
                        key = f"{item.category.__name__}: covariance is not full rank"
                    else:
                        key = f"{item.category.__name__}: {message}"
                    warning_counts[key] += 1
                warning_count = len(captured)
                warning_types = "; ".join(
                    f"{key} ({count})" for key, count in sorted(warning_counts.items())
                )
                warning_rows.append(
                    {
                        "Panel": panel_name,
                        "Estimator": estimator_name,
                        "Support_Fraction_Requested": requested_support,
                        "Warnings_Total": warning_count,
                        "Warning_Types_And_Counts": warning_types,
                    }
                )
                reference_distances = np.sqrt(np.maximum(model.mahalanobis(ref_z), 0.0))
                sample_distances = np.sqrt(np.maximum(model.mahalanobis(sample_z), 0.0))
                support_used = float(model.support_.mean())
            percentile = empirical_percentiles(reference_distances, sample_distances)
            for position, (_, metadata) in enumerate(sample_metadata.iterrows()):
                output_rows.append(
                    {
                        "Panel": panel_name,
                        "Panel_Size": len(panel),
                        "Estimator": estimator_name,
                        "Support_Fraction_Requested": support_fraction,
                        "Support_Fraction_Observed": support_used,
                        "Reference_N": len(ref_z),
                        "Reference_P95": float(np.quantile(reference_distances, 0.95)),
                        "Reference_P99": float(np.quantile(reference_distances, 0.99)),
                        "Reference_Max": float(np.max(reference_distances)),
                        "Dataset": metadata["Dataset"],
                        "Subject_ID": metadata["Subject_ID"],
                        "Phase": metadata["Analysis_Phase"],
                        "N_Raw_Samples": metadata["N_Raw_Samples"],
                        "Mahalanobis_Distance": float(sample_distances[position]),
                        "Empirical_Reference_Percentile": float(percentile[position]),
                        "Fit_Warning_Count": warning_count,
                        "Fit_Warning_Types": warning_types,
                    }
                )
    return pd.DataFrame(output_rows), pd.DataFrame(warning_rows)


def leave_one_cycle_out(reference: pd.DataFrame, profiles: pd.DataFrame) -> pd.DataFrame:
    rows = []
    cycles = sorted(reference["NHANES_Cycle"].dropna().astype(str).unique())
    for panel_name, panel in PANELS.items():
        sample_values, sample_metadata, _ = complete_panel(profiles, panel)
        for omitted_cycle in cycles:
            remaining = reference.loc[reference["NHANES_Cycle"].astype(str).ne(omitted_cycle)]
            ref_values, _, _ = complete_panel(remaining, panel)
            ref_z, center, scale = standardize_reference(ref_values, panel)
            covariance, stats = covariance_summary(ref_z)
            sample_z = standardize_profiles(sample_values, panel, center, scale)
            sample_distances = distances(sample_z, np.zeros(len(panel)), covariance)
            for position, (_, metadata) in enumerate(sample_metadata.iterrows()):
                rows.append(
                    {
                        "Panel": panel_name,
                        "Panel_Size": len(panel),
                        "Omitted_Cycle": omitted_cycle,
                        "Reference_N": stats["Reference_N"],
                        "Condition_Number": stats["Condition_Number"],
                        "Minimum_Eigenvalue": stats["Minimum_Eigenvalue"],
                        "Dataset": metadata["Dataset"],
                        "Subject_ID": metadata["Subject_ID"],
                        "Phase": metadata["Analysis_Phase"],
                        "Mahalanobis_Distance": float(sample_distances[position]),
                    }
                )
    return pd.DataFrame(rows)


def bootstrap_profiles(
    profiles: pd.DataFrame,
    reference: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    long_rows = []
    for panel_name, panel in PANELS.items():
        ref_values, _, _ = complete_panel(reference, panel)
        ref_z, center, scale = standardize_reference(ref_values, panel)
        covariance, _ = covariance_summary(ref_z)
        full_reference_distances = distances(ref_z, np.zeros(len(panel)), covariance)
        sorted_reference_distances = np.sort(full_reference_distances)
        sample_values, sample_metadata, _ = complete_panel(profiles, panel)
        sample_z = standardize_profiles(sample_values, panel, center, scale)
        rng = np.random.default_rng(SEED)
        for iteration in range(1, N_ITERATIONS + 1):
            indices = rng.integers(0, len(ref_z), size=len(ref_z))
            bootstrap = ref_z[indices]
            bootstrap_center = bootstrap.mean(axis=0)
            bootstrap_covariance = np.cov(bootstrap, rowvar=False, ddof=1)
            bootstrap_distances = distances(sample_z, bootstrap_center, bootstrap_covariance)
            bootstrap_percentiles = (
                np.searchsorted(sorted_reference_distances, bootstrap_distances, side="left")
                / len(sorted_reference_distances)
                * 100.0
            )
            for position, (_, metadata) in enumerate(sample_metadata.iterrows()):
                long_rows.append(
                    {
                        "Panel": panel_name,
                        "Iteration": iteration,
                        "Dataset": metadata["Dataset"],
                        "Subject_ID": metadata["Subject_ID"],
                        "Phase": metadata["Analysis_Phase"],
                        "Mahalanobis_Distance": float(bootstrap_distances[position]),
                        "Percentile_vs_Full_NHANES": float(bootstrap_percentiles[position]),
                        "Bootstrap_Reference_N": len(ref_z),
                    }
                )
    iterations = pd.DataFrame(long_rows)
    summaries = (
        iterations.groupby(["Panel", "Dataset", "Subject_ID", "Phase"], as_index=False)
        .agg(
            N_Iterations=("Iteration", "count"),
            Bootstrap_Reference_N=("Bootstrap_Reference_N", "first"),
            Distance_Median=("Mahalanobis_Distance", "median"),
            Distance_CI_2_5=("Mahalanobis_Distance", lambda values: values.quantile(0.025)),
            Distance_CI_97_5=("Mahalanobis_Distance", lambda values: values.quantile(0.975)),
            Percentile_Median=("Percentile_vs_Full_NHANES", "median"),
            Percentile_CI_2_5=("Percentile_vs_Full_NHANES", lambda values: values.quantile(0.025)),
            Percentile_CI_97_5=("Percentile_vs_Full_NHANES", lambda values: values.quantile(0.975)),
        )
    )
    return iterations, summaries


def within_person_scores(
    profiles: pd.DataFrame,
    delta_covariance: np.ndarray,
    null_distances: np.ndarray,
    second_exam_rows: int,
    matched_pairs: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    _, metadata, _ = complete_panel(profiles, PANEL_14)
    score_rows = []
    for (dataset, subject), subject_profiles in metadata.groupby(["Dataset", "Subject_ID"]):
        subject_meta = subject_profiles.set_index("Analysis_Phase")
        baseline_phase = "Preflight" if dataset == "Inspiration4" else "Pre-BR"
        if baseline_phase not in subject_meta.index:
            continue
        baseline = subject_meta.loc[baseline_phase, PANEL_14].to_numpy(dtype=float)
        comparison_phases = ["Postflight"] if dataset == "Inspiration4" else ["In-BR", "Post-BR"]
        for phase in comparison_phases:
            if phase not in subject_meta.index:
                continue
            change = subject_meta.loc[phase, PANEL_14].to_numpy(dtype=float) - baseline
            score = float(distances(change.reshape(1, -1), np.zeros(len(PANEL_14)), delta_covariance)[0])
            score_rows.append(
                {
                    "Dataset": dataset,
                    "Subject_ID": subject,
                    "Comparison": f"{phase} vs {baseline_phase}",
                    "N_Reference_Pairs": len(null_distances),
                    "Within_Person_Change_Distance": score,
                    "Empirical_Null_Percentile": float((null_distances < score).mean() * 100.0),
                    "Null_P95": float(np.quantile(null_distances, 0.95)),
                    "Change_Centered": False,
                }
            )
    summary = pd.DataFrame(
        [
            {
                "N_2001_2002_Second_Exam_Rows": second_exam_rows,
                "N_Matched_Repeat_SEQN": matched_pairs,
                "N_Complete_14_Repeat_Pairs": len(null_distances),
                "Null_Distance_Median": float(np.median(null_distances)),
                "Null_Distance_P95": float(np.quantile(null_distances, 0.95)),
                "Null_Centered_On_Mean_Difference": True,
                "Crew_Change_Centered": False,
                "RIDAGEYR_Available_For_Pair_Filter": False,
                "RIDEXPRG_Available_For_Pair_Filter": False,
            }
        ]
    )
    return pd.DataFrame(score_rows), summary


def write_table(frame: pd.DataFrame, filename: str) -> None:
    result = frame.copy()
    if "Analysis_Label" not in result.columns:
        result.insert(0, "Analysis_Label", ANALYSIS_LABEL)
    if "Seed" not in result.columns:
        result["Seed"] = SEED
    if "N_Iterations" not in result.columns:
        result["N_Iterations"] = N_ITERATIONS
    result.to_csv(OUTPUT_DIR / filename, index=False)


def style_axis(ax: plt.Axes, grid_axis: str = "y") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(0.7)
    ax.spines["bottom"].set_linewidth(0.7)
    ax.tick_params(width=0.7, length=3)
    ax.set_axisbelow(True)
    ax.grid(axis=grid_axis, color="#D9D9D9", linewidth=0.5, alpha=0.7)


def save_cycle_plot(cycle_audit: pd.DataFrame) -> None:
    main = cycle_audit.loc[
        cycle_audit["Exam_Type"].astype(str).str.lower().isin(REFERENCE_EXAM_TYPES)
    ]
    cycle_counts = main.groupby("NHANES_Cycle", as_index=False)["Rows"].sum().sort_values("NHANES_Cycle")
    fig, ax = plt.subplots(figsize=(11, 5.5))
    bars = ax.bar(
        cycle_counts["NHANES_Cycle"],
        cycle_counts["Rows"],
        color=PALETTE["blue"],
        edgecolor="white",
        linewidth=0.5,
    )
    ax.set_ylabel("Combined main-exam rows (n)")
    ax.set_xlabel("NHANES cycle")
    ax.set_title("NHANES chemistry records by cycle and exam type", loc="left")
    ax.tick_params(axis="x", rotation=30)
    ax.set_ylim(0, cycle_counts["Rows"].max() * 1.16)
    ax.bar_label(bars, labels=[f"{int(value):,}" for value in cycle_counts["Rows"]], padding=3)
    style_axis(ax)
    fig.text(0.5, 0.025, ANALYSIS_LABEL, ha="center", va="bottom")
    fig.subplots_adjust(left=0.10, right=0.98, bottom=0.22, top=0.86)
    fig.savefig(
        OUTPUT_DIR / "nhanes_cycle_rows.png",
        dpi=300,
        bbox_inches="tight",
        pad_inches=0.18,
        facecolor="white",
    )
    plt.close(fig)


def save_conditioning_plot(conditioning: pd.DataFrame) -> None:
    scenarios = ["all_main_cycles", "duplicate_adjusted_drop_2017-2018"]
    labels = []
    for scenario in scenarios:
        counts = conditioning.loc[conditioning["Reference_Scenario"].eq(scenario)].set_index("Panel")["Reference_N"]
        labels.append(
            f"{'All main cycles' if scenario == scenarios[0] else 'Drop BIOPRO_J'}\n"
            f"n14={int(counts['14 measured']):,}; n17={int(counts['17 comparator']):,}"
        )
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.8))
    x = np.arange(len(scenarios))
    width = 0.32
    panel_colors = [PALETTE["blue"], PALETTE["orange"]]
    legend_handles = [
        Patch(facecolor=panel_colors[0], label="14 measured"),
        Patch(facecolor=panel_colors[1], label="17 comparator"),
    ]
    for index, panel_name in enumerate(PANELS):
        subset = conditioning.loc[conditioning["Reference_Scenario"].isin(scenarios)]
        by_scenario = subset.loc[subset["Panel"].eq(panel_name)].set_index("Reference_Scenario")
        condition_values = [by_scenario.loc[scenario, "Condition_Number"] for scenario in scenarios]
        eigenvalues = [by_scenario.loc[scenario, "Minimum_Eigenvalue"] for scenario in scenarios]
        condition_bars = axes[0].bar(
            x + (index - 0.5) * width,
            [value - 1 for value in condition_values],
            width,
            bottom=1,
            color=panel_colors[index],
        )
        eigen_bars = axes[1].bar(
            x + (index - 0.5) * width,
            eigenvalues,
            width,
            color=panel_colors[index],
        )
        if panel_name == "14 measured":
            condition_labels = ["~11", "~11"]
        else:
            condition_labels = [f"{value:.1e}".replace("e+", "e") for value in condition_values]
        for bar, value, label in zip(condition_bars, condition_values, condition_labels):
            axes[0].annotate(
                label,
                (bar.get_x() + bar.get_width() / 2, value),
                xytext=(0, 7),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7.5,
                color=panel_colors[index],
                clip_on=True,
            )
        for bar, value in zip(eigen_bars, eigenvalues):
            center = bar.get_x() + bar.get_width() / 2
            if panel_name == "14 measured":
                axes[1].annotate(
                    f"{value:.2f}",
                    (center, value),
                    xytext=(0, 6),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=7.5,
                    color=panel_colors[index],
                    clip_on=True,
                )
            else:
                axes[1].scatter(
                    [center],
                    [0],
                    color=panel_colors[index],
                    marker="s",
                    s=22,
                    zorder=5,
                    clip_on=False,
                )
                axes[1].annotate(
                    "≈ 0\n(rank 15/17)",
                    (center, 0),
                    xytext=(0, 7),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=7.5,
                    color=panel_colors[index],
                    clip_on=False,
                    zorder=6,
                )
    axes[0].set_yscale("log")
    axes[0].set_ylim(bottom=1, top=max(conditioning["Condition_Number"]) * 100)
    axes[0].set_ylabel("Condition number (unitless; log scale)")
    axes[1].set_ylabel("Smallest eigenvalue (standardized covariance)")
    for ax in axes:
        ax.set_xticks(x, labels, rotation=0, ha="center")
        style_axis(ax)
    axes[1].set_ylim(0.0, 0.30)
    axes[0].set_title("A. Covariance conditioning", loc="left")
    axes[1].set_title("B. Minimum eigenvalue", loc="left")
    fig.suptitle("NHANES reference covariance by panel and cycle policy", y=0.99)
    fig.legend(
        handles=legend_handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.935),
        ncol=2,
        frameon=False,
    )
    fig.text(0.5, 0.025, ANALYSIS_LABEL, ha="center", va="bottom")
    fig.subplots_adjust(left=0.10, right=0.98, bottom=0.24, top=0.79, wspace=0.3)
    fig.savefig(
        OUTPUT_DIR / "reference_covariance_conditioning.png",
        dpi=300,
        bbox_inches="tight",
        pad_inches=0.18,
        facecolor="white",
    )
    plt.close(fig)


def save_mcd_plot(distances_table: pd.DataFrame) -> None:
    methods = [
        "Classical covariance",
        "MinCovDet default support_fraction",
        "MinCovDet support_fraction=0.9",
    ]
    method_colors = [PALETTE["blue"], PALETTE["vermillion"], PALETTE["bluish_green"]]
    method_markers = ["o", "s", "^"]
    fig, axes = plt.subplots(2, 1, figsize=(14, 11), sharex=True)
    offsets = np.linspace(-0.2, 0.2, len(methods))
    for panel_index, (axis, panel_name) in enumerate(zip(axes, PANELS)):
        panel_data = distances_table.loc[distances_table["Panel"].eq(panel_name)]
        profiles = (
            panel_data.loc[panel_data["Subject_ID"].notna(), ["Dataset", "Subject_ID", "Phase"]]
            .drop_duplicates()
            .sort_values(["Dataset", "Subject_ID", "Phase"])
            .reset_index(drop=True)
        )
        labels = [f"{row.Dataset}\n{row.Subject_ID} {row.Phase}" for row in profiles.itertuples()]
        for method, offset, color, marker in zip(methods, offsets, method_colors, method_markers):
            method_data = panel_data.loc[panel_data["Estimator"].eq(method)].set_index(
                ["Dataset", "Subject_ID", "Phase"]
            )
            vals = [
                method_data.loc[(row.Dataset, row.Subject_ID, row.Phase), "Mahalanobis_Distance"]
                for row in profiles.itertuples()
            ]
            axis.scatter(
                np.arange(len(vals)) + offset,
                vals,
                s=26,
                label=method,
                color=color,
                marker=marker,
                edgecolor="white",
                linewidth=0.4,
                zorder=3,
            )
        axis.set_ylabel("Mahalanobis distance (unitless)")
        reference_n = int(panel_data["Reference_N"].dropna().iloc[0])
        axis.set_title(
            f"{'A' if panel_index == 0 else 'B'}. {panel_name}: n={len(profiles)} profiles; "
            f"NHANES reference n={reference_n:,}",
            loc="left",
        )
        axis.set_xticks(np.arange(len(labels)), labels, rotation=45, ha="right")
        style_axis(axis)
    axes[0].tick_params(labelbottom=False)
    axes[-1].set_xlabel("Participant-phase profile")
    fig.suptitle("Classical and robust covariance distance comparison", y=0.99)
    handles = [
        Line2D(
            [0],
            [0],
            color=color,
            marker=marker,
            linestyle="None",
            markeredgecolor="white",
            label=method,
        )
        for method, color, marker in zip(methods, method_colors, method_markers)
    ]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.95), ncol=3, frameon=False)
    fig.text(0.5, 0.025, ANALYSIS_LABEL, ha="center", va="bottom")
    fig.subplots_adjust(left=0.09, right=0.98, bottom=0.23, top=0.82, hspace=0.55)
    fig.savefig(
        OUTPUT_DIR / "classical_vs_mcd_distances.png",
        dpi=300,
        bbox_inches="tight",
        pad_inches=0.18,
        facecolor="white",
    )
    plt.close(fig)


def save_bootstrap_plot(summaries: pd.DataFrame) -> None:
    fig, axes = plt.subplots(2, 1, figsize=(14, 11), sharex=True)
    for panel_index, (axis, panel_name) in enumerate(zip(axes, PANELS)):
        panel_rows = summaries.loc[summaries["Panel"].eq(panel_name)]
        profiles = (
            panel_rows[["Dataset", "Subject_ID", "Phase"]]
            .drop_duplicates()
            .sort_values(["Dataset", "Subject_ID", "Phase"])
            .reset_index(drop=True)
        )
        labels = [f"{row.Dataset}\n{row.Subject_ID} {row.Phase}" for row in profiles.itertuples()]
        panel_data = panel_rows.set_index(
            ["Dataset", "Subject_ID", "Phase"]
        )
        medians = []
        lower = []
        upper = []
        for row in profiles.itertuples():
            summary = panel_data.loc[(row.Dataset, row.Subject_ID, row.Phase)]
            medians.append(summary["Distance_Median"])
            lower.append(summary["Distance_Median"] - summary["Distance_CI_2_5"])
            upper.append(summary["Distance_CI_97_5"] - summary["Distance_Median"])
        axis.errorbar(
            np.arange(len(medians)),
            medians,
            yerr=np.array([lower, upper]),
            fmt="o",
            capsize=2.5,
            markersize=4,
            linewidth=1.1,
            color=PALETTE["blue"],
            ecolor=PALETTE["blue"],
        )
        axis.set_ylabel("Mahalanobis distance (unitless)")
        reference_n = int(panel_data["Bootstrap_Reference_N"].iloc[0])
        axis.set_title(
            f"{'A' if panel_index == 0 else 'B'}. {panel_name}: n={len(profiles)} profiles; "
            f"NHANES n={reference_n:,}; {N_ITERATIONS} resamples",
            loc="left",
        )
        axis.set_xticks(np.arange(len(labels)), labels, rotation=45, ha="right")
        style_axis(axis)
    axes[0].tick_params(labelbottom=False)
    axes[-1].set_xlabel("Participant-phase profile")
    fig.suptitle(f"Bootstrap distance medians and 95% percentile intervals (n={N_ITERATIONS})", y=0.99)
    fig.text(0.5, 0.025, ANALYSIS_LABEL, ha="center", va="bottom")
    fig.subplots_adjust(left=0.09, right=0.98, bottom=0.23, top=0.88, hspace=0.55)
    fig.savefig(
        OUTPUT_DIR / "bootstrap_distance_intervals.png",
        dpi=300,
        bbox_inches="tight",
        pad_inches=0.18,
        facecolor="white",
    )
    plt.close(fig)


def save_loco_plot(loco: pd.DataFrame) -> None:
    fig, axes = plt.subplots(2, 1, figsize=(12, 9), sharex=True)
    cycles = sorted(loco["Omitted_Cycle"].unique())
    for panel_index, (axis, panel_name) in enumerate(zip(axes, PANELS)):
        panel_data = loco.loc[loco["Panel"].eq(panel_name)]
        medians = panel_data.groupby("Omitted_Cycle")["Mahalanobis_Distance"].median().reindex(cycles)
        profile_count = panel_data[["Dataset", "Subject_ID", "Phase"]].drop_duplicates().shape[0]
        axis.plot(
            cycles,
            medians,
            marker="o" if panel_index == 0 else "s",
            linestyle="-" if panel_index == 0 else "--",
            color=PALETTE["blue"] if panel_index == 0 else PALETTE["orange"],
            linewidth=1.4,
            markersize=4,
        )
        axis.set_ylabel("Median profile distance (unitless)")
        axis.set_title(
            f"{'A' if panel_index == 0 else 'B'}. {panel_name}: n={profile_count} profiles",
            loc="left",
        )
        axis.tick_params(axis="x", rotation=35)
        style_axis(axis)
    axes[0].tick_params(labelbottom=False)
    axes[-1].set_xlabel("NHANES cycle omitted")
    fig.suptitle("Leave-one-cycle-out sensitivity of cohort distances", y=0.99)
    fig.text(0.5, 0.025, ANALYSIS_LABEL, ha="center", va="bottom")
    fig.subplots_adjust(left=0.10, right=0.98, bottom=0.19, top=0.88, hspace=0.48)
    fig.savefig(
        OUTPUT_DIR / "leave_one_cycle_out_distances.png",
        dpi=300,
        bbox_inches="tight",
        pad_inches=0.18,
        facecolor="white",
    )
    plt.close(fig)


def save_within_person_plot(null_distances: np.ndarray, crew_scores: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(11, 6.2))
    ax.hist(
        null_distances,
        bins=32,
        color=PALETTE["sky_blue"],
        alpha=0.78,
        edgecolor="white",
        linewidth=0.5,
    )
    p95 = float(np.quantile(null_distances, 0.95))
    ax.axvline(
        p95,
        color=PALETTE["vermillion"],
        linestyle="--",
        linewidth=1.5,
        label=f"Repeat-pair P95 = {p95:.2f}",
    )
    dataset_styles = {
        "Inspiration4": (PALETTE["blue"], "-"),
        "Bed Rest": (PALETTE["bluish_green"], ":"),
    }
    for dataset, (color, linestyle) in dataset_styles.items():
        dataset_scores = crew_scores.loc[crew_scores["Dataset"].eq(dataset)]
        for index, row in enumerate(dataset_scores.itertuples()):
            ax.axvline(
                row.Within_Person_Change_Distance,
                color=color,
                linestyle=linestyle,
                alpha=0.85,
                linewidth=1.2,
                label=f"{dataset} (n={len(dataset_scores)})" if index == 0 else "_nolegend_",
            )
    ax.set_xlabel("Mahalanobis distance (unitless)")
    ax.set_ylabel(f"NHANES repeat pairs (n={len(null_distances)})")
    style_axis(ax)
    fig.suptitle(
        f"Within-person change scores vs 2001–2002 repeat-pair null "
        f"(n={len(crew_scores)} comparisons)",
        y=0.99,
    )
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.15), ncol=3, frameon=False)
    fig.text(0.5, 0.025, ANALYSIS_LABEL, ha="center", va="bottom")
    fig.subplots_adjust(left=0.10, right=0.98, bottom=0.16, top=0.81)
    fig.savefig(
        OUTPUT_DIR / "within_person_repeat_pair_null.png",
        dpi=300,
        bbox_inches="tight",
        pad_inches=0.18,
        facecolor="white",
    )
    plt.close(fig)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    nhanes_raw = pd.read_csv(NHANES_PATH, low_memory=False)
    nhanes = load_nhanes(NHANES_PATH)
    main = nhanes.loc[
        nhanes["exam_type"].astype("string").str.lower().isin(REFERENCE_EXAM_TYPES)
    ].copy()
    all_main = main.copy()
    duplicate_adjusted = main.loc[main["NHANES_Cycle"].astype(str).ne("2017-2018")].copy()
    reference_scenarios = {
        "all_main_cycles": all_main,
        "duplicate_adjusted_drop_2017-2018": duplicate_adjusted,
    }
    cycle_audit = make_cycle_audit(nhanes_raw)
    duplicate_check = duplicate_cycle_check(nhanes_raw)
    availability = reference_availability(
        nhanes_raw,
        ROOT / "output" / "Workbooks" / "LUNAR_NHANES_OVERLAP_Data_Wide_v2.csv",
    )

    i4_profiles = read_i4_profiles(I4_PATH)
    bedrest_profiles, bedrest_join_audit = read_bedrest_profiles(
        BEDREST_FLIGHT_CHEM_PATH,
        BEDREST_OTHER_PATH,
    )
    profiles = pd.concat([i4_profiles, bedrest_profiles], ignore_index=True, sort=False)
    sample_profile_output = profiles[
        [
            "Dataset",
            "Subject_ID",
            "Analysis_Phase",
            "N_Raw_Samples",
            "Calcium_Source",
            *PANEL_17,
        ]
    ].copy()

    repeat_rows = nhanes_raw.loc[
        nhanes_raw["nhanes_cycle"].astype("string").eq("2001-2002")
        & nhanes_raw["source_file"].eq("L40_2_B.xpt")
    ]
    repeat_main = nhanes_raw.loc[
        nhanes_raw["nhanes_cycle"].astype("string").eq("2001-2002")
        & nhanes_raw["source_file"].eq("L40_B.xpt")
    ]
    matched_pairs = int(
        repeat_main["SEQN"].isin(repeat_rows["SEQN"]).sum()
    )
    repeat_audit, delta_covariance, null_distances, second_exam_rows, paired_rows = repeat_pair_analysis(
        nhanes_raw
    )
    if paired_rows != matched_pairs:
        raise ValueError(f"Repeat pair join count {paired_rows} does not match identifier count {matched_pairs}.")
    crew_scores, null_summary = within_person_scores(
        profiles,
        delta_covariance,
        null_distances,
        second_exam_rows,
        matched_pairs,
    )

    distances_table, mcd_warnings = reference_distance_and_mcd(profiles, duplicate_adjusted)
    loco = leave_one_cycle_out(duplicate_adjusted, profiles)
    bootstrap_iterations, bootstrap_summaries = bootstrap_profiles(profiles, duplicate_adjusted)

    repeated_marker_audit = pd.DataFrame(
        [
            {
                "Variable": variable,
                "Second_Exam_Field_Present": fields[1] in nhanes_raw.columns,
                "Second_Exam_Nonmissing_2001_2002": int(
                    pd.to_numeric(
                        repeat_rows[fields[1]] if fields[1] in repeat_rows else pd.Series(dtype=float),
                        errors="coerce",
                    ).notna().sum()
                ),
            }
            for variable, fields in NHANES_REPEAT_COLUMNS.items()
        ]
    )
    reference_metric_rows = []
    for scenario_name, scenario in reference_scenarios.items():
        for panel_name, panel in PANELS.items():
            values, _, _ = complete_panel(scenario, panel)
            z, _, _ = standardize_reference(values, panel)
            covariance, stats = covariance_summary(z)
            metric = {
                **stats,
                "Reference_Scenario": scenario_name,
                "Panel": panel_name,
                "Panel_Size": len(panel),
                "Largest_Eigenvalue": float(np.linalg.eigvalsh(covariance).max()),
            }
            reference_metric_rows.append(metric)
    reference_metrics = pd.DataFrame(reference_metric_rows)

    availability["Repeat_Pair_N"] = len(null_distances)
    availability["Analysis_Label"] = ANALYSIS_LABEL
    availability["Seed"] = SEED
    availability["N_Iterations"] = N_ITERATIONS
    cycle_audit["Rows_After_Main_Exam_Only"] = np.where(
        cycle_audit["Exam_Type"].astype(str).str.lower().isin(REFERENCE_EXAM_TYPES),
        cycle_audit["Rows"],
        0,
    )
    repeat_audit = repeat_audit.merge(
        repeated_marker_audit,
        on=["Variable"],
        how="left",
        validate="one_to_one",
    )
    null_summary["Repeat_Pair_Source"] = "NHANES 2001-2002 L40_B.xpt + L40_2_B.xpt rows in combined CSV"
    null_summary["Demographic_Filter"] = "None; RIDAGEYR and RIDEXPRG unavailable for these pairs"
    null_summary["Calcium_Source"] = "LBXSCA / LB2SCA; same NHANES chemistry units"

    metadata = pd.DataFrame(
        [
            {
                "Analysis_Label": ANALYSIS_LABEL,
                "Seed": SEED,
                "N_Iterations": N_ITERATIONS,
                "Python": sys.version.split()[0],
                "NumPy": np.__version__,
                "pandas": pd.__version__,
                "SciPy": scipy.__version__,
                "scikit_learn": sklearn.__version__,
                "NHANES_Input": str(NHANES_PATH.relative_to(ROOT)),
                "NHANES_Primary_Cycle_Policy": "main exams; exclude BIOPRO_J 2017-2018 because 5,881 exact complete vectors recur in P_BIOPRO",
                "NHANES_Repeat_Exam_Policy": "exclude second_exam rows from cross-sectional reference; use paired LBXS/LB2 values only for within-person null",
                "BedRest_Calcium_Policy": "use MR010G Flight Chem total calcium mg/dL only; do not combine calcium assays or units",
                "Derived_Variables": "Globulin, A/G ratio, and BUN/creatinine ratio recomputed from phase-level means",
                "Missing_Data": "no imputation; complete-case row selection separately by panel and analysis",
                "Bootstrap": "1,000 row-resamples of NHANES complete-case reference, with replacement; percentile 95% intervals",
                "Within_Person_Pairs": len(null_distances),
            }
        ]
    )

    write_table(metadata, "run_metadata.csv")
    write_table(cycle_audit, "nhanes_cycle_audit.csv")
    write_table(duplicate_check, "nhanes_cycle_duplicate_check.csv")
    write_table(availability, "reference_data_availability.csv")
    write_table(repeat_audit, "nhanes_repeat_pair_audit.csv")
    write_table(reference_metrics, "reference_conditioning.csv")
    write_table(distances_table, "mahalanobis_classical_vs_mcd.csv")
    write_table(mcd_warnings, "mcd_fit_warnings.csv")
    write_table(loco, "nhanes_leave_one_cycle_out.csv")
    write_table(bootstrap_iterations, "bootstrap_mahalanobis_iterations.csv")
    write_table(bootstrap_summaries, "bootstrap_mahalanobis_ci.csv")
    write_table(crew_scores, "within_person_change_scores.csv")
    write_table(null_summary, "within_person_null_summary.csv")
    write_table(sample_profile_output, "sample_phase_profiles.csv")
    write_table(bedrest_join_audit, "bedrest_input_join_audit.csv")

    save_cycle_plot(cycle_audit)
    save_conditioning_plot(reference_metrics)
    save_mcd_plot(distances_table)
    save_bootstrap_plot(bootstrap_summaries)
    save_loco_plot(loco)
    save_within_person_plot(null_distances, crew_scores)

    print(f"Analysis label: {ANALYSIS_LABEL}")
    print(f"Seed: {SEED}; bootstrap iterations: {N_ITERATIONS}")
    print(f"2001-2002 second-exam rows: {second_exam_rows}; matched SEQN: {matched_pairs}")
    print(f"Complete 14-marker repeat pairs: {len(null_distances)}")
    print("2017-2018 / 2017-March 2020 exact complete-vector overlap:")
    print(duplicate_check.to_string(index=False))
    print("Reference covariance conditioning:")
    print(reference_metrics[["Reference_Scenario", "Panel", "Reference_N", "Condition_Number", "Minimum_Eigenvalue"]].to_string(index=False))
    print("Classical and MCD subject-phase distance medians:")
    print(
        distances_table.loc[distances_table["Subject_ID"].notna()]
        .groupby(["Panel", "Estimator", "Dataset", "Phase"])["Mahalanobis_Distance"]
        .median()
        .to_string()
    )
    print("MCD fit warnings by panel and estimator:")
    print(mcd_warnings.to_string(index=False))
    print("Within-person repeat-pair null:")
    print(null_summary.to_string(index=False))
    print(f"Outputs: {OUTPUT_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
