#!/usr/bin/env python3
"""Exploratory / post-submission NHANES cycle-shift and cycle-policy sensitivity."""
from __future__ import annotations

import sys
import warnings
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "NHANES"))
sys.path.insert(0, str(REPO_ROOT / "scripts" / "bedrest"))
sys.path.insert(0, str(REPO_ROOT / "scripts" / "cross_dataset"))

import lunar_full_reference_mahalanobis as full_reference  # noqa: E402
import reference_population as reference  # noqa: E402
import run_reference_population_scenarios as scenarios  # noqa: E402
import build_bedrest_campaign1_overlap_summary as bedrest_builder  # noqa: E402


ANALYSIS_STATUS = "Exploratory / post-submission"
DIRECT_MARKERS = reference.DIRECT_14
PROFILE_ID_COLUMNS = ["Dataset", "Subject_ID", "Analysis_Phase"]
REFERENCE_CRITERIA = {
    "R1": scenarios.SCENARIOS[1],
    "R2": scenarios.SCENARIOS[2],
    "R7": scenarios.SCENARIOS[7],
}
REFERENCE_IDS = ("R1", "R2", "R7")
CYCLE_ORDER = (
    "1999-2000",
    "2001-2002",
    "2003-2004",
    "2005-2006",
    "2007-2008",
    "2009-2010",
    "2011-2012",
    "2013-2014",
    "2015-2016",
    "2017-March 2020",
    "2021-2023",
)
CYCLE_DURATIONS = {
    cycle: (3.2 if cycle == "2017-March 2020" else 2.0)
    for cycle in CYCLE_ORDER
}
CYCLE_WEIGHT_COLUMNS = {
    cycle: ("WTMECPRP" if cycle == "2017-March 2020" else "WTMEC2YR")
    for cycle in CYCLE_ORDER
}
CYCLE_POLICIES = {
    "all_11_cycles": CYCLE_ORDER,
    "drop_2021_2023": CYCLE_ORDER[:-1],
    "drop_1999_2000": CYCLE_ORDER[1:],
    "drop_both_endpoints": CYCLE_ORDER[1:-1],
    "era_1999_2016": CYCLE_ORDER[:9],
    "era_2017_2023": CYCLE_ORDER[9:],
}
POLICY_LABELS = {
    "all_11_cycles": "All 11\ncycles",
    "drop_2021_2023": "Drop\n2021–23",
    "drop_1999_2000": "Drop\n1999–00",
    "drop_both_endpoints": "Drop both\nendpoints",
    "era_1999_2016": "1999–2016",
    "era_2017_2023": "2017–2023",
}
CREW_ROUTES = {
    "Inspiration4": "inspiration4",
    "Bed Rest Flight Chemistry": "bedrest_flightchem",
    "Bed Rest pooled overlap workbook v3": "bedrest_pooled_v3",
}
OKABE_ITO = {
    "blue": "#0072B2",
    "orange": "#E69F00",
    "green": "#009E73",
    "vermillion": "#D55E00",
    "sky": "#56B4E9",
    "purple": "#CC79A7",
    "black": "#000000",
}


def _reference_path() -> Path:
    return REPO_ROOT / "output" / "exploratory" / "nhanes_reference" / "nhanes_reference_linked.csv.gz"


def _output_dir() -> Path:
    return REPO_ROOT / "output" / "exploratory" / "nhanes_cycle_shift_sensitivity"


def load_reference_table() -> pd.DataFrame:
    """Load the PR #11 linked reference without imputation or external inputs."""
    path = _reference_path()
    if not path.exists():
        raise FileNotFoundError(f"PR #11 linked NHANES reference is missing: {path}")
    table = pd.read_csv(path, low_memory=False)
    if len(table) != 73_478:
        raise AssertionError(f"expected 73,478 PR #11 reference rows; found {len(table):,}")
    if set(table["nhanes_cycle"].dropna().astype(str)) != set(CYCLE_ORDER):
        raise AssertionError("linked reference does not contain the expected 11 NHANES cycles")
    return table


def _profile_wide(
    rows: pd.DataFrame,
    *,
    dataset: str,
    subject_column: str,
    phase_column: str,
    variable_column: str,
    value_column: str,
    phase_map: dict[str, str],
) -> pd.DataFrame:
    data = rows.copy()
    data[variable_column] = data[variable_column].replace({"UREA NITROGEN (BUN)": "BUN"})
    data[value_column] = pd.to_numeric(data[value_column], errors="coerce")
    data["Analysis_Phase"] = data[phase_column].map(phase_map)
    data = data.dropna(subset=[subject_column, "Analysis_Phase", variable_column, value_column])
    grouped = data.groupby(
        [subject_column, "Analysis_Phase", variable_column], as_index=False
    )[value_column].mean()
    wide = grouped.pivot(
        index=[subject_column, "Analysis_Phase"],
        columns=variable_column,
        values=value_column,
    ).reset_index()
    wide = wide.rename(columns={subject_column: "Subject_ID"})
    wide.insert(0, "Dataset", dataset)
    missing = [marker for marker in DIRECT_MARKERS if marker not in wide.columns]
    if missing:
        raise ValueError(f"{dataset} profiles are missing direct markers: {missing}")
    wide = wide.dropna(subset=DIRECT_MARKERS).reset_index(drop=True)
    return wide[PROFILE_ID_COLUMNS + DIRECT_MARKERS]


def load_crew_profiles() -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Build 8 I4 and 18 Bed Rest phase profiles from repository sources."""
    i4_path = REPO_ROOT / "output" / "Workbooks" / "LUNAR_Inspiration4_OVERLAP_Summary_v1.xlsx"
    i4 = pd.read_excel(i4_path, sheet_name="Overlap_Data")
    i4 = i4[i4["Variable"].isin(DIRECT_MARKERS)].copy()
    i4["Analysis_Phase"] = np.where(
        i4["Timepoint"].isin(full_reference.I4_PRE_TIMEPOINTS),
        "Preflight",
        np.where(i4["Timepoint"].isin(full_reference.I4_POST_TIMEPOINTS), "Postflight", None),
    )
    i4 = i4.dropna(subset=["Analysis_Phase", "Subject_ID"])
    i4_wide = _profile_wide(
        i4,
        dataset="Inspiration4",
        subject_column="Subject_ID",
        phase_column="Analysis_Phase",
        variable_column="Variable",
        value_column="Value",
        phase_map={"Preflight": "Preflight", "Postflight": "Postflight"},
    )

    raw_dir = REPO_ROOT / "data" / "raw" / "BR_UTMB" / "Campaign01" / "CRF"
    raw = bedrest_builder.build_master_long(raw_dir)
    raw["Inspiration4_Variable"] = raw["Inspiration4_Variable"].replace(
        {"UREA NITROGEN (BUN)": "BUN"}
    )
    raw = raw[
        raw["Subject_ID"].isin(bedrest_builder.OVERLAP_COHORT)
        & raw["Inspiration4_Variable"].isin(DIRECT_MARKERS)
    ].copy()

    flight_sources = {
        "MR010G_Campaign_1_Flight_Chem_Profile.csv",
        "MR010G_Campaign_1_Other.csv",
    }
    flight = raw[raw["Source_File"].isin(flight_sources)].copy()
    flight = flight[
        flight["Inspiration4_Variable"].ne("ALBUMIN")
        | flight["Source_File"].eq("MR010G_Campaign_1_Other.csv")
    ]
    flight = flight[
        flight["Inspiration4_Variable"].ne("CALCIUM")
        | flight["Unit"].astype(str).str.strip().str.lower().eq("mg/dl")
    ]
    flight_wide = _profile_wide(
        flight,
        dataset="Bed Rest Flight Chemistry",
        subject_column="Subject_ID",
        phase_column="Test_Phase",
        variable_column="Inspiration4_Variable",
        value_column="Value_Numeric",
        phase_map={"PRE_TEST": "Pre-BR", "IN_TEST": "In-BR", "POST_TEST": "Post-BR"},
    )

    pooled_path = REPO_ROOT / "output" / "Workbooks" / "LUNAR_BedRest_Campaign1_OVERLAP_Summary_v3.xlsx"
    pooled = pd.read_excel(pooled_path, sheet_name="Overlap_Data")
    pooled["Inspiration4_Variable"] = pooled["Inspiration4_Variable"].replace(
        {"UREA NITROGEN (BUN)": "BUN"}
    )
    pooled = pooled[
        pooled["Subject_ID"].isin(bedrest_builder.OVERLAP_COHORT)
        & pooled["Inspiration4_Variable"].isin(DIRECT_MARKERS)
    ].copy()
    calcium = pooled["Inspiration4_Variable"].eq("CALCIUM")
    total_calcium_mgdl = (
        pooled["Unit"].astype(str).str.strip().str.lower().eq("mg/dl")
        & ~pooled["Variable_Raw"].astype(str).str.contains("ionized", case=False, na=False)
    )
    pooled = pooled[~calcium | total_calcium_mgdl]
    pooled_wide = _profile_wide(
        pooled,
        dataset="Bed Rest pooled overlap workbook v3",
        subject_column="Subject_ID",
        phase_column="Test_Phase",
        variable_column="Inspiration4_Variable",
        value_column="Value_Numeric",
        phase_map={"PRE_TEST": "Pre-BR", "IN_TEST": "In-BR", "POST_TEST": "Post-BR"},
    )

    profiles = pd.concat([i4_wide, flight_wide, pooled_wide], ignore_index=True)
    expected = {
        "Inspiration4": 8,
        "Bed Rest Flight Chemistry": 9,
        "Bed Rest pooled overlap workbook v3": 9,
    }
    observed = profiles.groupby("Dataset").size().to_dict()
    if observed != expected:
        raise AssertionError(f"expected 8 I4 and 9 profiles per Bed Rest route; found {observed}")
    routes = {
        "Inspiration4": i4_wide,
        "Bed Rest Flight Chemistry": flight_wide,
        "Bed Rest pooled overlap workbook v3": pooled_wide,
    }
    return profiles, routes


def duration_pooled_weights(frame: pd.DataFrame) -> tuple[np.ndarray, dict[str, float]]:
    """Build NCHS pooled MEC weights using 2.0/T or 3.2/T cycle-duration factors."""
    cycles = frame["nhanes_cycle"].astype(str).to_numpy()
    raw_weights = np.full(len(frame), np.nan, dtype=float)
    for cycle in pd.unique(cycles):
        if cycle not in CYCLE_WEIGHT_COLUMNS:
            raise ValueError(f"unrecognized NHANES cycle: {cycle}")
        weight_column = CYCLE_WEIGHT_COLUMNS[cycle]
        if weight_column not in frame.columns:
            raise ValueError(f"missing required weight column {weight_column}")
        mask = cycles == cycle
        raw_weights[mask] = pd.to_numeric(frame.loc[mask, weight_column], errors="coerce")

    valid = np.isfinite(raw_weights) & (raw_weights > 0)
    active_cycles = [cycle for cycle in CYCLE_ORDER if np.any(valid & (cycles == cycle))]
    if not active_cycles:
        raise ValueError("no positive finite NHANES survey weights are available")
    total_years = float(sum(CYCLE_DURATIONS[cycle] for cycle in active_cycles))
    weights = np.zeros(len(frame), dtype=float)
    for cycle in active_cycles:
        mask = valid & (cycles == cycle)
        weights[mask] = raw_weights[mask] * CYCLE_DURATIONS[cycle] / total_years
    return weights, {
        "T_years": total_years,
        "n_weight_valid": int(valid.sum()),
        "n_weight_excluded": int((~valid).sum()),
    }


def between_cycle_r2(values: object, cycles: object) -> float:
    """Return unweighted one-way ANOVA between-cycle SS / total SS, as percent."""
    y = pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(dtype=float)
    group = pd.Series(cycles).astype("object").to_numpy()
    valid = np.isfinite(y) & pd.notna(group)
    y, group = y[valid], group[valid]
    if len(y) < 2:
        raise ValueError("between-cycle R2 requires at least two valid observations")
    grand = float(y.mean())
    total_ss = float(np.square(y - grand).sum())
    if total_ss == 0:
        return 0.0
    between_ss = sum(
        int(mask.sum()) * (float(y[mask].mean()) - grand) ** 2
        for cycle in pd.unique(group)
        for mask in [group == cycle]
    )
    return float(100.0 * between_ss / total_ss)


def age_sex_adjusted_cycle_shifts(
    values: object,
    ages: object,
    sexes: object,
    cycles: object,
    *,
    scale: float = 1.0,
) -> tuple[dict[str, float], float]:
    """Fit OLS with age, age-squared, sex and cycle indicators; return centered shifts.

    The outcome is supplied on its analysis scale. Age is centered before squaring,
    which spans the same AGE / AGE^2 model while improving numerical conditioning.
    Cycle predictions are standardized to a shared age/sex distribution and centered
    by the observed cycle sizes. The second result is the partial cycle R2 percent.
    """
    y = pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(dtype=float)
    age = pd.to_numeric(pd.Series(ages), errors="coerce").to_numpy(dtype=float)
    sex = pd.Series(sexes).astype(str).str.lower().map({"male": 0.0, "female": 1.0}).to_numpy()
    cycle = pd.Series(cycles).astype("object").to_numpy()
    valid = np.isfinite(y) & np.isfinite(age) & np.isfinite(sex) & pd.notna(cycle)
    y, age, sex, cycle = y[valid], age[valid], sex[valid], cycle[valid]
    present_cycles = [c for c in CYCLE_ORDER if np.any(cycle == c)]
    if len(present_cycles) < 2:
        raise ValueError("age/sex cycle adjustment requires at least two represented cycles")

    age_centered = age - age.mean()
    covariates = np.column_stack(
        [np.ones(len(y)), age_centered, np.square(age_centered), sex]
    )
    cycle_dummies = np.column_stack([cycle == c for c in present_cycles[1:]]).astype(float)
    reduced_beta = np.linalg.lstsq(covariates, y, rcond=None)[0]
    full_design = np.column_stack([covariates, cycle_dummies])
    full_beta = np.linalg.lstsq(full_design, y, rcond=None)[0]
    reduced_sse = float(np.square(y - covariates @ reduced_beta).sum())
    full_sse = float(np.square(y - full_design @ full_beta).sum())
    partial_r2 = 0.0 if reduced_sse <= 0 else max(0.0, 100.0 * (reduced_sse - full_sse) / reduced_sse)

    common_covariates = covariates.mean(axis=0)
    adjusted_means = {}
    for index, cycle_name in enumerate(present_cycles):
        cycle_effect = 0.0 if index == 0 else float(full_beta[3 + index])
        adjusted_means[cycle_name] = float(common_covariates @ full_beta[:4] + cycle_effect)
    counts = {name: int((cycle == name).sum()) for name in present_cycles}
    center = float(np.average(
        [adjusted_means[name] for name in present_cycles],
        weights=[counts[name] for name in present_cycles],
    ))
    shifts = {
        name: float((adjusted_means[name] - center) / scale)
        for name in present_cycles
    }
    return shifts, partial_r2


def _base_transformed_stats(table: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    transformed = reference.transform(table, DIRECT_MARKERS).dropna()
    return transformed.mean(), transformed.std(ddof=1)


def _raw_cycle_shift_benchmark(cycle_shifts: pd.DataFrame) -> None:
    benchmark_path = (
        REPO_ROOT
        / "output"
        / "exploratory"
        / "nhanes_reference"
        / "cycle_mean_shift_sd_units.csv"
    )
    benchmark = pd.read_csv(benchmark_path).set_index("nhanes_cycle")
    observed = cycle_shifts[cycle_shifts["reference_population"].eq("R1")]
    observed = observed.pivot(index="nhanes_cycle", columns="marker", values="raw_unweighted_shift_sd")
    observed = observed.reindex(index=CYCLE_ORDER, columns=DIRECT_MARKERS)
    benchmark = benchmark.reindex(index=CYCLE_ORDER, columns=DIRECT_MARKERS)
    if observed.isna().any().any() or benchmark.isna().any().any():
        raise AssertionError("cycle-shift benchmark is missing rows or markers")
    if not np.array_equal(np.round(observed.to_numpy(), 2), np.round(benchmark.to_numpy(), 2)):
        differences = np.nanmax(np.abs(observed.to_numpy() - benchmark.to_numpy()))
        raise AssertionError(
            f"R1 raw shifts do not reproduce PR #11 cycle_mean_shift_sd_units.csv; max delta={differences:.6g}"
        )


def analyze_cycle_shifts(
    table: pd.DataFrame,
    *,
    global_mean: pd.Series | None = None,
    global_sd: pd.Series | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Estimate raw, age/sex-adjusted and NCHS-weighted shifts for R1/R2/R7."""
    if global_mean is None or global_sd is None:
        global_mean, global_sd = _base_transformed_stats(table)
    rows = []
    for reference_id, criteria in REFERENCE_CRITERIA.items():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            subset, _ = reference.select_reference(table, criteria)
        transformed = reference.transform(subset, DIRECT_MARKERS)
        complete = transformed.notna().all(axis=1)
        subset = subset.loc[complete].copy()
        transformed = transformed.loc[complete]
        if subset.empty:
            raise AssertionError(f"{reference_id} has no complete reference records")
        standardized = (transformed - global_mean) / global_sd
        weights, weight_audit = duration_pooled_weights(subset)
        cycle_values = subset["nhanes_cycle"].astype(str).to_numpy()
        present_cycles = [c for c in CYCLE_ORDER if np.any(cycle_values == c)]

        for marker in DIRECT_MARKERS:
            y = standardized[marker].to_numpy(dtype=float)
            raw_mean = float(y.mean())
            adjusted, partial_r2 = age_sex_adjusted_cycle_shifts(
                y,
                subset["AGE"],
                subset["SEX"],
                cycle_values,
                scale=1.0,
            )
            raw_r2 = between_cycle_r2(y, cycle_values)
            weighted_mean = float(np.average(y[weights > 0], weights=weights[weights > 0]))
            for cycle in present_cycles:
                mask = cycle_values == cycle
                raw_shift = float(y[mask].mean() - raw_mean)
                weighted_mask = mask & (weights > 0)
                if not weighted_mask.any():
                    raise AssertionError(f"{reference_id} cycle {cycle} has no positive survey weight")
                cycle_weighted_mean = float(
                    np.average(y[weighted_mask], weights=weights[weighted_mask])
                )
                rows.append({
                    "analysis_status": ANALYSIS_STATUS,
                    "reference_population": reference_id,
                    "reference_definition": criteria.describe(),
                    "nhanes_cycle": cycle,
                    "marker": marker,
                    "N_cycle": int(mask.sum()),
                    "N_reference": int(len(subset)),
                    "N_age_sex_model_cycle": int(mask.sum()),
                    "N_weighted_cycle": int(weighted_mask.sum()),
                    "T_years": weight_audit["T_years"],
                    "raw_unweighted_shift_sd": raw_shift,
                    "age_sex_adjusted_shift_sd": adjusted[cycle],
                    "nchs_weighted_shift_sd": (cycle_weighted_mean - weighted_mean),
                    "between_cycle_R2_pct": raw_r2,
                    "between_cycle_R2_pct_after_age_sex": partial_r2,
                    "NCHS_weight_excluded": weight_audit["n_weight_excluded"],
                })

    result = pd.DataFrame(rows)
    _raw_cycle_shift_benchmark(result)
    delta = compute_endpoint_deltas(result)
    return result, delta


def compute_endpoint_deltas(cycle_shifts: pd.DataFrame) -> pd.DataFrame:
    """Compute 2021–2023 minus 2017–March 2020 shifts for each reference/marker."""
    methods = {
        "raw_unweighted_shift_sd": "delta_raw_unweighted_sd",
        "age_sex_adjusted_shift_sd": "delta_age_sex_adjusted_sd",
        "nchs_weighted_shift_sd": "delta_nchs_weighted_sd",
    }
    rows = []
    for reference_id in REFERENCE_IDS:
        group = cycle_shifts[cycle_shifts["reference_population"].eq(reference_id)]
        for marker in DIRECT_MARKERS:
            part = group[group["marker"].eq(marker)].set_index("nhanes_cycle")
            if not {"2017-March 2020", "2021-2023"}.issubset(part.index):
                raise AssertionError(f"endpoint cycle shifts unavailable for {reference_id} / {marker}")
            row = {
                "analysis_status": ANALYSIS_STATUS,
                "reference_population": reference_id,
                "marker": marker,
                "N_2017_March_2020": int(part.loc["2017-March 2020", "N_cycle"]),
                "N_2021_2023": int(part.loc["2021-2023", "N_cycle"]),
            }
            for input_col, output_col in methods.items():
                row[output_col] = float(
                    part.loc["2021-2023", input_col] - part.loc["2017-March 2020", input_col]
                )
            rows.append(row)
    return pd.DataFrame(rows)


def _validate_pr11_reference(
    reference_id: str,
    model: reference.ReferenceModel,
) -> None:
    criteria = REFERENCE_CRITERIA[reference_id]
    summary_path = (
        REPO_ROOT
        / "output"
        / "exploratory"
        / "reference_population"
        / "reference_population_summary.csv"
    )
    expected_summary = pd.read_csv(summary_path)
    expected = expected_summary[
        expected_summary["reference"].eq(criteria.describe())
        & expected_summary["panel"].astype(str).isin(("14", "14 markers"))
        & expected_summary["estimator"].eq("empirical")
    ]
    if len(expected) != 1:
        raise AssertionError(f"PR #11 has no unique 14-marker benchmark for {reference_id}")
    expected_row = expected.iloc[0]
    if model.n != int(expected_row["N"]) or not np.isclose(
        model.percentiles["P95"], float(expected_row["P95"]), rtol=0, atol=1e-10
    ):
        raise AssertionError(f"{reference_id} all-cycle reference differs from PR #11")


def _validate_pr11_scores(
    reference_id: str,
    scores: pd.DataFrame,
) -> None:
    criteria = REFERENCE_CRITERIA[reference_id]
    expected_path = (
        REPO_ROOT
        / "output"
        / "exploratory"
        / "reference_population"
        / "profile_scores_by_reference.csv"
    )
    expected = pd.read_csv(expected_path)
    expected = expected[
        expected["reference"].eq(criteria.describe())
        & expected["panel"].astype(str).eq("14")
        & expected["estimator"].eq("empirical")
    ].copy()
    for route, benchmark_dataset in (
        ("Inspiration4", "Inspiration4"),
        ("Bed Rest Flight Chemistry", "Bed Rest"),
    ):
        observed_route = scores[scores["Dataset"].eq(route)].copy()
        observed_route["Dataset"] = benchmark_dataset
        expected_route = expected[expected["Dataset"].eq(benchmark_dataset)]
        compared = observed_route.merge(
            expected_route[PROFILE_ID_COLUMNS + ["D", "empirical_percentile", "above_P95"]],
            on=PROFILE_ID_COLUMNS,
            how="left",
            validate="one_to_one",
            suffixes=("_observed", "_expected"),
        )
        if (
            len(compared) != len(observed_route)
            or compared["D_expected"].isna().any()
        ):
            raise AssertionError(f"{reference_id} profile IDs do not match PR #11")
        for name in ("D", "empirical_percentile"):
            if not np.allclose(
                compared[f"{name}_observed"],
                compared[f"{name}_expected"],
                rtol=0,
                atol=1e-10,
            ):
                raise AssertionError(f"{reference_id} {route} {name} differs from PR #11")
        if not np.array_equal(
            compared["above_P95_observed"].astype(bool).to_numpy(),
            compared["above_P95_expected"].astype(bool).to_numpy(),
        ):
            raise AssertionError(f"{reference_id} {route} exceedance flags differ from PR #11")


def _summary_route_fields(scores: pd.DataFrame, route: str) -> dict[str, object]:
    part = scores[scores["Dataset"].eq(route)]
    pre_phases = {"Preflight"} if route == "Inspiration4" else {"Pre-BR"}
    pre = part[part["Analysis_Phase"].isin(pre_phases)]["D"]
    key = CREW_ROUTES[route]
    return {
        f"{key}_profile_n": int(len(part)),
        f"{key}_above_P95_n": int(part["above_P95"].sum()),
        f"{key}_median_pre_distance": float(pre.median()) if not pre.empty else np.nan,
    }


def _make_policy_summary_row(
    *,
    reference_id: str,
    cycle_policy: str,
    cycle_left_out: str,
    allowed_cycles: tuple[str, ...],
    model: reference.ReferenceModel,
    scores: pd.DataFrame,
) -> dict[str, object]:
    present_cycles = sorted(
        set(allowed_cycles) & set(scores.attrs.get("reference_cycles", allowed_cycles)),
        key=CYCLE_ORDER.index,
    )
    row: dict[str, object] = {
        "analysis_status": ANALYSIS_STATUS,
        "reference_population": reference_id,
        "cycle_policy": cycle_policy,
        "cycle_left_out": cycle_left_out,
        "cycles_included": ";".join(present_cycles),
        "n_cycles": len(present_cycles),
        "N": model.n,
        "condition_number": model.condition_number,
        "min_eig": model.min_eigenvalue,
        "P50": model.percentiles["P50"],
        "P95": model.percentiles["P95"],
        "P99": model.percentiles["P99"],
    }
    for route in CREW_ROUTES:
        row.update(_summary_route_fields(scores, route))
    return row


def _fit_policy_model(
    table: pd.DataFrame,
    reference_id: str,
    allowed_cycles: tuple[str, ...],
) -> tuple[reference.ReferenceModel, pd.DataFrame, list[str]]:
    criteria = replace(REFERENCE_CRITERIA[reference_id], cycles=allowed_cycles)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        subset, _ = reference.select_reference(table, criteria)
    model = reference.fit_reference(subset, criteria, panel="14", estimator="empirical")
    transformed = reference.transform(subset, DIRECT_MARKERS)
    complete_rows = subset.loc[transformed.notna().all(axis=1)]
    present_cycles = [c for c in CYCLE_ORDER if c in set(complete_rows["nhanes_cycle"].astype(str))]
    return model, subset, present_cycles


def _score_profiles(
    model: reference.ReferenceModel,
    profiles: pd.DataFrame,
    reference_id: str,
    cycle_policy: str,
) -> pd.DataFrame:
    scores = model.score(profiles, PROFILE_ID_COLUMNS)
    if scores["D"].isna().any():
        raise AssertionError("crew profiles must be complete on the direct 14-marker panel")
    scores.insert(0, "cycle_policy", cycle_policy)
    scores.insert(0, "reference_population", reference_id)
    scores.insert(0, "analysis_status", ANALYSIS_STATUS)
    scores.insert(3, "reference_N", model.n)
    return scores


def analyze_cycle_policies(
    table: pd.DataFrame,
    profiles: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, dict[str, float]]]:
    """Fit six primary policies and 22 R1/R2 leave-one-cycle-out references."""
    summary_rows: list[dict[str, object]] = []
    score_frames: list[pd.DataFrame] = []
    benchmark_checks: dict[str, dict[str, float]] = {}

    for reference_id in REFERENCE_IDS:
        for cycle_policy, allowed_cycles in CYCLE_POLICIES.items():
            model, _, present_cycles = _fit_policy_model(table, reference_id, allowed_cycles)
            scores = _score_profiles(model, profiles, reference_id, cycle_policy)
            scores.attrs["reference_cycles"] = present_cycles
            if cycle_policy == "all_11_cycles":
                _validate_pr11_reference(reference_id, model)
                _validate_pr11_scores(reference_id, scores)
                benchmark_checks[reference_id] = {
                    "N": float(model.n),
                    "P95": float(model.percentiles["P95"]),
                }
                score_frames.append(scores)
            else:
                score_frames.append(scores)
            summary_rows.append(_make_policy_summary_row(
                reference_id=reference_id,
                cycle_policy=cycle_policy,
                cycle_left_out="",
                allowed_cycles=allowed_cycles,
                model=model,
                scores=scores,
            ))

    for reference_id in ("R1", "R2"):
        for cycle in CYCLE_ORDER:
            allowed_cycles = tuple(c for c in CYCLE_ORDER if c != cycle)
            model, _, present_cycles = _fit_policy_model(table, reference_id, allowed_cycles)
            scores = _score_profiles(model, profiles, reference_id, f"leave_one_cycle_out:{cycle}")
            scores.attrs["reference_cycles"] = present_cycles
            summary_rows.append(_make_policy_summary_row(
                reference_id=reference_id,
                cycle_policy="leave_one_cycle_out",
                cycle_left_out=cycle,
                allowed_cycles=allowed_cycles,
                model=model,
                scores=scores,
            ))

    scores = pd.concat(score_frames, ignore_index=True)
    core_policy_count = len(CYCLE_POLICIES) * len(REFERENCE_IDS)
    expected_score_count = core_policy_count * len(profiles)
    if len(scores) != expected_score_count:
        raise AssertionError(
            f"expected {expected_score_count} crew-policy scores, found {len(scores)}"
        )
    summary = pd.DataFrame(summary_rows)
    if len(summary) != len(CYCLE_POLICIES) * len(REFERENCE_IDS) + 22:
        raise AssertionError("cycle-policy summary does not contain the expected primary and LOCO rows")
    validate_summary_exceedances(summary, scores)
    return summary, scores, benchmark_checks


def validate_summary_exceedances(summary: pd.DataFrame, scores: pd.DataFrame) -> None:
    """Assert every main-policy exceedance count equals its underlying profile rows."""
    core = summary[summary["cycle_policy"].isin(CYCLE_POLICIES)]
    for row in core.itertuples(index=False):
        subset = scores[
            scores["reference_population"].eq(row.reference_population)
            & scores["cycle_policy"].eq(row.cycle_policy)
        ]
        for route, key in CREW_ROUTES.items():
            route_scores = subset[subset["Dataset"].eq(route)]
            observed = int(route_scores["above_P95"].sum())
            if observed != int(getattr(row, f"{key}_above_P95_n")):
                raise AssertionError(
                    f"{row.reference_population}/{row.cycle_policy}/{route} exceedance count differs"
                )


def run_analysis() -> dict[str, object]:
    table = load_reference_table()
    profiles, routes = load_crew_profiles()
    global_mean, global_sd = _base_transformed_stats(table)
    cycle_shifts, endpoint_deltas = analyze_cycle_shifts(
        table, global_mean=global_mean, global_sd=global_sd
    )
    policy_summary, crew_scores, benchmark_checks = analyze_cycle_policies(table, profiles)
    return {
        "reference_table": table,
        "profiles": profiles,
        "profiles_by_route": routes,
        "cycle_shifts": cycle_shifts,
        "endpoint_deltas": endpoint_deltas,
        "policy_summary": policy_summary,
        "crew_scores": crew_scores,
        "benchmark_checks": benchmark_checks,
    }


def _plot_style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.titlesize": 11,
        "axes.labelsize": 10,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "figure.dpi": 120,
        "savefig.dpi": 300,
    })


def make_figure1(cycle_shifts: pd.DataFrame, path: Path) -> None:
    """Plot R2 raw and age/sex-adjusted standardized cycle shifts."""
    _plot_style()
    r2 = cycle_shifts[cycle_shifts["reference_population"].eq("R2")]
    raw = r2.pivot(index="marker", columns="nhanes_cycle", values="raw_unweighted_shift_sd")
    adjusted = r2.pivot(
        index="marker", columns="nhanes_cycle", values="age_sex_adjusted_shift_sd"
    )
    raw = raw.reindex(index=DIRECT_MARKERS, columns=CYCLE_ORDER)
    adjusted = adjusted.reindex(index=DIRECT_MARKERS, columns=CYCLE_ORDER)
    limit = max(float(np.nanmax(np.abs(raw.to_numpy()))), float(np.nanmax(np.abs(adjusted.to_numpy()))))
    limit = max(limit, 0.5)

    fig, axes = plt.subplots(1, 2, figsize=(15.5, 8.2), sharey=True)
    image = None
    for axis, data, title in (
        (axes[0], raw, "A. Raw unweighted shift (SD)"),
        (axes[1], adjusted, "B. Age- and sex-adjusted shift (SD)"),
    ):
        image = axis.imshow(
            data.to_numpy(dtype=float),
            aspect="auto",
            interpolation="nearest",
            cmap="RdBu_r",
            vmin=-limit,
            vmax=limit,
        )
        axis.set_title(title, loc="left", fontweight="bold", pad=12)
        axis.set_xticks(range(len(CYCLE_ORDER)))
        axis.set_xticklabels(CYCLE_ORDER, rotation=42, ha="right")
        axis.set_yticks(range(len(DIRECT_MARKERS)))
        axis.axvline(8.5, color="#333333", linewidth=1.1, linestyle="--")
        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)
        axis.tick_params(axis="both", length=0)
    axes[0].set_yticklabels(DIRECT_MARKERS)
    axes[0].set_ylabel("Directly measured marker")
    axes[1].tick_params(axis="y", labelleft=False)
    axes[1].set_xlabel("NHANES cycle")
    axes[0].set_xlabel("NHANES cycle")
    fig.subplots_adjust(left=0.25, right=0.91, bottom=0.21, top=0.87, wspace=0.08)
    fig.suptitle(
        "NHANES between-cycle marker shifts in adults 18–64 (R2)",
        fontsize=12,
        fontweight="bold",
        y=0.96,
    )
    color_axis = fig.add_axes([0.925, 0.23, 0.018, 0.59])
    colorbar = fig.colorbar(image, cax=color_axis)
    colorbar.set_label("Shift from R2 mean (full R1 SD units)")
    fig.text(
        0.5,
        0.04,
        "Dashed divider marks the start of the Roche Cobas era. Exploratory / post-submission.",
        ha="center",
        va="center",
        fontsize=8,
    )
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def make_figure2(policy_summary: pd.DataFrame, crew_scores: pd.DataFrame, path: Path) -> None:
    """Plot reference P95/conditioning and R2 participant distances by cycle policy."""
    _plot_style()
    core = policy_summary[policy_summary["cycle_policy"].isin(CYCLE_POLICIES)].copy()
    policy_order = list(CYCLE_POLICIES)
    colors = {"R1": OKABE_ITO["blue"], "R2": OKABE_ITO["orange"], "R7": OKABE_ITO["green"]}
    fig = plt.figure(figsize=(14.5, 10.0))
    grid = fig.add_gridspec(2, 2, height_ratios=[0.85, 1.35], hspace=0.78, wspace=0.28)
    p95_axis = fig.add_subplot(grid[0, 0])
    condition_axis = fig.add_subplot(grid[0, 1], sharex=p95_axis)
    crew_axis = fig.add_subplot(grid[1, :])
    x = np.arange(len(policy_order))

    for reference_id in REFERENCE_IDS:
        part = core[core["reference_population"].eq(reference_id)].set_index("cycle_policy").reindex(policy_order)
        p95_axis.plot(
            x, part["P95"], marker="o", linewidth=1.8, markersize=5,
            color=colors[reference_id], label=reference_id,
        )
        condition_axis.plot(
            x, part["condition_number"], marker="o", linewidth=1.8, markersize=5,
            color=colors[reference_id], label=reference_id,
        )
    p95_axis.set_title("Empirical P95 (14-marker distance)", loc="left")
    condition_axis.set_title("Covariance condition number", loc="left")
    p95_axis.set_ylabel("P95 (dimensionless)")
    condition_axis.set_ylabel("Condition number")
    for axis in (p95_axis, condition_axis):
        axis.set_xticks(x)
        axis.set_xticklabels([POLICY_LABELS[p] for p in policy_order])
        axis.grid(axis="y", color="#CCCCCC", linewidth=0.6, alpha=0.6)
        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)
    p95_axis.legend(title="Reference", frameon=False, ncol=3, loc="best")

    r2_scores = crew_scores[
        crew_scores["reference_population"].eq("R2")
        & crew_scores["cycle_policy"].isin(policy_order)
    ].copy()
    route_order = list(CREW_ROUTES)
    route_styles = {
        "Inspiration4": (OKABE_ITO["blue"], "o"),
        "Bed Rest Flight Chemistry": (OKABE_ITO["orange"], "s"),
        "Bed Rest pooled overlap workbook v3": (OKABE_ITO["green"], "^"),
    }
    offsets = {
        "Inspiration4": -0.22,
        "Bed Rest Flight Chemistry": 0.0,
        "Bed Rest pooled overlap workbook v3": 0.22,
    }
    for route in route_order:
        color, marker = route_styles[route]
        part = r2_scores[r2_scores["Dataset"].eq(route)]
        for policy_index, policy in enumerate(policy_order):
            group = part[part["cycle_policy"].eq(policy)].sort_values(
                ["Subject_ID", "Analysis_Phase"]
            )
            jitter = np.linspace(-0.075, 0.075, len(group)) if len(group) > 1 else np.array([0.0])
            center = policy_index + offsets[route]
            crew_axis.scatter(
                center + jitter,
                group["D"],
                s=24,
                alpha=0.7,
                color=color,
                marker=marker,
                edgecolors="white",
                linewidths=0.35,
                zorder=3,
            )
            median = float(group["D"].median())
            crew_axis.scatter(
                [center],
                [median],
                s=64,
                color=color,
                marker="D",
                edgecolors="#222222",
                linewidths=0.7,
                zorder=4,
            )

    thresholds = (
        core[core["reference_population"].eq("R2")]
        .set_index("cycle_policy")
        .reindex(policy_order)["P95"]
        .to_numpy(dtype=float)
    )
    crew_axis.plot(
        x,
        thresholds,
        color=OKABE_ITO["black"],
        linestyle="--",
        marker="",
        linewidth=1.7,
        label="R2 empirical P95",
        zorder=2,
    )
    crew_axis.set_xticks(x)
    crew_axis.set_xticklabels([POLICY_LABELS[p] for p in policy_order])
    crew_axis.set_ylabel("14-marker Mahalanobis distance (dimensionless)")
    crew_axis.set_xlabel("NHANES cycle policy")
    crew_axis.set_ylim(bottom=0)
    crew_axis.grid(axis="y", color="#CCCCCC", linewidth=0.6, alpha=0.6)
    crew_axis.spines["top"].set_visible(False)
    crew_axis.spines["right"].set_visible(False)
    handles = [
        plt.Line2D([0], [0], color=route_styles[route][0], marker=route_styles[route][1],
                   linestyle="None", label=route)
        for route in route_order
    ]
    handles.append(plt.Line2D([0], [0], color=OKABE_ITO["black"], linestyle="--", label="R2 empirical P95"))
    crew_axis.legend(handles=handles, frameon=False, loc="upper center", ncol=4,
                     bbox_to_anchor=(0.5, -0.19))
    fig.text(
        0.055,
        0.965,
        "A. Reference P95 & Condition Number across cycle policies (R1, R2, R7)",
        ha="left",
        va="top",
        fontsize=11,
        fontweight="bold",
    )
    crew_axis.set_title(
        "B. Bed Rest (Flight Chemistry & pooled v3) and Inspiration4 distances across cycle policies on R2",
        loc="left",
        pad=12,
        fontsize=11,
        fontweight="bold",
    )
    fig.subplots_adjust(left=0.11, right=0.97, top=0.91, bottom=0.18)
    fig.text(
        0.5,
        0.025,
        "Points show participant-phase scores; diamonds show route medians. R7 excludes 1999–2000 on PR #11. Exploratory / post-submission.",
        ha="center",
        va="center",
        fontsize=8,
    )
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def write_outputs(results: dict[str, object]) -> None:
    out_dir = _output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = (
        ("cycle_shifts", "cycle_shifts_raw_vs_adjusted.csv"),
        ("endpoint_deltas", "delta_2021_2023_vs_2017_2020.csv"),
        ("policy_summary", "cycle_policy_reference_summary.csv"),
        ("crew_scores", "crew_scores_by_cycle_policy.csv"),
    )
    for key, filename in outputs:
        results[key].to_csv(out_dir / filename, index=False, float_format="%.12g")
    make_figure1(results["cycle_shifts"], out_dir / "figure1_nhanes_cycle_shift_heatmap.png")
    make_figure2(
        results["policy_summary"],
        results["crew_scores"],
        out_dir / "figure2_cycle_policy_crew_sensitivity.png",
    )


def main() -> None:
    results = run_analysis()
    write_outputs(results)
    cycle_summary = (
        results["cycle_shifts"]
        .query("reference_population == 'R2'")
        .groupby("marker", as_index=False)
        .agg(
            max_abs_raw_shift=("raw_unweighted_shift_sd", lambda s: float(s.abs().max())),
            max_abs_adjusted_shift=("age_sex_adjusted_shift_sd", lambda s: float(s.abs().max())),
            between_cycle_R2_pct=("between_cycle_R2_pct", "first"),
        )
        .sort_values("between_cycle_R2_pct", ascending=False)
    )
    print("PR #11 all-cycle benchmarks (R1/R2/R7):")
    print(pd.DataFrame(results["benchmark_checks"]).T.to_string())
    print("\n2021-2023 minus 2017-March 2020 (R2, SD units):")
    print(
        results["endpoint_deltas"]
        .query("reference_population == 'R2'")
        .to_string(index=False)
    )
    print("\nR2 markers ranked by between-cycle R2:")
    print(cycle_summary.head(8).to_string(index=False))
    print("\nCycle-policy reference summary:")
    print(
        results["policy_summary"]
        .query("cycle_policy in @CYCLE_POLICIES")
        [["reference_population", "cycle_policy", "N", "condition_number", "P50", "P95", "P99",
          "bedrest_flightchem_above_P95_n", "bedrest_pooled_v3_above_P95_n",
          "inspiration4_above_P95_n"]]
        .to_string(index=False)
    )
    print(f"\nWrote exploratory outputs to {_output_dir().relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
