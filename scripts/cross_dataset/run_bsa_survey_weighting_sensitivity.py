#!/usr/bin/env python3
"""Exploratory NHANES survey-weighting and PSU-bootstrap sensitivity analysis."""
from __future__ import annotations

import sys
import warnings
from dataclasses import dataclass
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

import reference_population as reference  # noqa: E402
import run_reference_population_scenarios as scenarios  # noqa: E402
import build_bedrest_campaign1_overlap_summary as bedrest_builder  # noqa: E402
import lunar_full_reference_mahalanobis as full_reference  # noqa: E402


ANALYSIS_STATUS = "Exploratory / post-submission"
DIRECT_MARKERS = reference.DIRECT_14
REFERENCE_IDS = {f"R{i}": item for i, item in enumerate(scenarios.SCENARIOS)}
CORE_REFERENCE_IDS = ("R0", "R1", "R2", "R3", "R4", "R7")
WEIGHT_SCHEMES = ("unweighted", "nchs_pooled", "equal_cycle_weighted")
CYCLE_DURATIONS = {
    "1999-2000": 2.0,
    "2001-2002": 2.0,
    "2003-2004": 2.0,
    "2005-2006": 2.0,
    "2007-2008": 2.0,
    "2009-2010": 2.0,
    "2011-2012": 2.0,
    "2013-2014": 2.0,
    "2015-2016": 2.0,
    "2017-March 2020": 3.2,
    "2021-2023": 2.0,
}
WEIGHT_COLUMNS = {
    cycle: ("WTMECPRP" if duration == 3.2 else "WTMEC2YR")
    for cycle, duration in CYCLE_DURATIONS.items()
}
N_ITERATIONS = 1000
BOOTSTRAP_SEED = 42
PROFILE_ID_COLUMNS = ["Dataset", "Subject_ID", "Analysis_Phase"]
OKABE_ITO = {
    "blue": "#0072B2",
    "orange": "#E69F00",
    "green": "#009E73",
    "vermillion": "#D55E00",
    "sky": "#56B4E9",
    "purple": "#CC79A7",
    "black": "#000000",
    "yellow": "#F0E442",
}


@dataclass
class ReferenceFit:
    mean: np.ndarray
    sd: np.ndarray
    covariance: np.ndarray
    precision: np.ndarray
    condition_number: float
    min_eigenvalue: float
    n: int
    n_eff: float
    distances: np.ndarray
    distance_weights: np.ndarray
    percentiles: dict[str, float]
    transformed: np.ndarray


def _as_finite_numeric(values: object) -> np.ndarray:
    return pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(dtype=float)


def kish_effective_sample_size(weights: np.ndarray) -> float:
    weights = np.asarray(weights, dtype=float)
    weights = weights[np.isfinite(weights) & (weights > 0)]
    if not len(weights):
        return 0.0
    return float(weights.sum() ** 2 / np.square(weights).sum())


def weighted_quantile(values: np.ndarray, weights: np.ndarray, quantiles: float | list[float]) -> np.ndarray:
    """Inverse weighted empirical CDF: smallest value whose CDF reaches q."""
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)
    qs = np.atleast_1d(np.asarray(quantiles, dtype=float))
    valid = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
    if not valid.any():
        raise ValueError("weighted quantile requires at least one finite positive-weight value")
    if ((qs < 0) | (qs > 1)).any():
        raise ValueError("quantiles must lie between 0 and 1")
    x = values[valid]
    w = weights[valid]
    order = np.argsort(x, kind="mergesort")
    x = x[order]
    cumulative = np.cumsum(w[order])
    positions = np.searchsorted(cumulative, qs * cumulative[-1], side="left")
    return x[np.minimum(positions, len(x) - 1)]


def weighted_moments(values: np.ndarray, weights: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Population weighted mean, SD and covariance (sum-weight divisor)."""
    x = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    valid = np.isfinite(x).all(axis=1) & np.isfinite(w) & (w > 0)
    x, w = x[valid], w[valid]
    if len(x) < 2 or w.sum() <= 0:
        raise ValueError("weighted moments require at least two positive-weight complete rows")
    mean = np.sum(x * w[:, None], axis=0) / w.sum()
    variance = np.sum(np.square(x - mean) * w[:, None], axis=0) / w.sum()
    if (variance <= 0).any():
        raise ValueError("weighted moments contain a constant marker")
    sd = np.sqrt(variance)
    centered = x - mean
    covariance = (centered * w[:, None]).T @ centered / w.sum()
    return mean, sd, covariance


def build_survey_weights(frame: pd.DataFrame, scheme: str) -> tuple[np.ndarray, dict]:
    """Return row weights (zero means excluded) and a weight-exclusion audit."""
    if scheme == "unweighted":
        return np.ones(len(frame), dtype=float), {
            "weight_column": "none",
            "n_weight_missing": 0,
            "n_weight_nonpositive": 0,
            "n_weight_nonfinite": 0,
            "n_weight_excluded": 0,
            "n_cycles": int(frame["nhanes_cycle"].nunique()),
            "T_years": float(
                sum(CYCLE_DURATIONS[str(c)] for c in frame["nhanes_cycle"].dropna().unique())
            ),
        }
    if scheme not in {"nchs_pooled", "equal_cycle_weighted"}:
        raise ValueError(f"unsupported weighting scheme: {scheme}")
    if "nhanes_cycle" not in frame:
        raise ValueError("nhanes_cycle is required to construct survey weights")

    cycles = frame["nhanes_cycle"].astype(str).to_numpy()
    raw = np.full(len(frame), np.nan, dtype=float)
    columns_used = set()
    for cycle in pd.unique(cycles):
        if cycle not in WEIGHT_COLUMNS:
            raise ValueError(f"no NCHS duration/weight mapping for cycle {cycle!r}")
        column = WEIGHT_COLUMNS[cycle]
        columns_used.add(column)
        if column not in frame:
            raise ValueError(f"required survey-weight column {column} is missing")
        row_mask = cycles == cycle
        raw[row_mask] = _as_finite_numeric(frame.loc[row_mask, column])

    missing = np.isnan(raw)
    nonfinite = ~np.isfinite(raw) & ~missing
    nonpositive = np.isfinite(raw) & (raw <= 0)
    valid = np.isfinite(raw) & (raw > 0)
    out = np.zeros(len(frame), dtype=float)
    active_cycles = sorted(set(cycles[valid]))
    if not active_cycles:
        raise ValueError(f"no valid survey weights remain for {scheme}")

    if scheme == "nchs_pooled":
        total_years = sum(CYCLE_DURATIONS[cycle] for cycle in active_cycles)
        for cycle in active_cycles:
            mask = (cycles == cycle) & valid
            out[mask] = raw[mask] * (CYCLE_DURATIONS[cycle] / total_years)
    else:
        n_cycles = len(active_cycles)
        for cycle in active_cycles:
            mask = (cycles == cycle) & valid
            out[mask] = raw[mask] / raw[mask].sum() / n_cycles
        total_years = sum(CYCLE_DURATIONS[cycle] for cycle in active_cycles)

    return out, {
        "weight_column": ";".join(sorted(columns_used)),
        "n_weight_missing": int(missing.sum()),
        "n_weight_nonpositive": int(nonpositive.sum()),
        "n_weight_nonfinite": int(nonfinite.sum()),
        "n_weight_excluded": int((~valid).sum()),
        "n_cycles": len(active_cycles),
        "T_years": float(total_years),
    }


def _fit_weighted_transformed(values: np.ndarray, weights: np.ndarray) -> ReferenceFit:
    x = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    valid = np.isfinite(x).all(axis=1) & np.isfinite(w) & (w > 0)
    x, w = x[valid], w[valid]
    mean, sd, _ = weighted_moments(x, w)
    z = (x - mean) / sd
    covariance = (z * w[:, None]).T @ z / w.sum()
    eigenvalues = np.linalg.eigvalsh(covariance)
    tolerance = eigenvalues.max() * covariance.shape[0] * np.finfo(float).eps
    precision = np.linalg.pinv(covariance, hermitian=True)
    distances = _mahalanobis_distances(z, precision)
    percentiles = {
        f"P{q}": float(weighted_quantile(distances, w, q / 100)[0])
        for q in (50, 95, 99)
    }
    condition = (
        float(eigenvalues.max() / eigenvalues.min())
        if eigenvalues.min() > tolerance
        else float("inf")
    )
    return ReferenceFit(
        mean=mean,
        sd=sd,
        covariance=covariance,
        precision=precision,
        condition_number=condition,
        min_eigenvalue=float(eigenvalues.min()),
        n=len(x),
        n_eff=kish_effective_sample_size(w),
        distances=distances,
        distance_weights=w,
        percentiles=percentiles,
        transformed=x,
    )


def _fit_unweighted(subset: pd.DataFrame, criteria) -> ReferenceFit:
    model = reference.fit_reference(subset, criteria, panel=DIRECT_MARKERS, estimator="empirical")
    transformed = reference.transform(subset, DIRECT_MARKERS).to_numpy(dtype=float)
    complete = np.isfinite(transformed).all(axis=1)
    transformed = transformed[complete]
    return ReferenceFit(
        mean=model.mean.to_numpy(dtype=float),
        sd=model.sd.to_numpy(dtype=float),
        covariance=model.covariance.to_numpy(dtype=float),
        precision=model.precision.to_numpy(dtype=float),
        condition_number=model.condition_number,
        min_eigenvalue=model.min_eigenvalue,
        n=model.n,
        n_eff=float(model.n),
        distances=model.self_distances,
        distance_weights=np.ones(model.n, dtype=float),
        percentiles={f"P{q}": float(model.percentiles[f"P{q}"]) for q in (50, 95, 99)},
        transformed=transformed,
    )


def _mahalanobis_distances(z: np.ndarray, precision: np.ndarray) -> np.ndarray:
    d2 = np.einsum("ij,jk,ik->i", z, precision, z, optimize=True)
    return np.sqrt(np.clip(d2, 0, None))


def fit_reference_scheme(subset: pd.DataFrame, criteria, scheme: str) -> tuple[ReferenceFit, pd.DataFrame, dict]:
    transformed = reference.transform(subset, DIRECT_MARKERS)
    values = transformed.to_numpy(dtype=float)
    complete = np.isfinite(values).all(axis=1)
    complete_rows = subset.loc[complete].copy()
    values = values[complete]
    if scheme == "unweighted":
        fitted = _fit_unweighted(complete_rows, criteria)
        return fitted, complete_rows, {
            "n_complete_case_before_weight": len(complete_rows),
            "n_weight_excluded": 0,
            "n_weight_missing": 0,
            "n_weight_nonpositive": 0,
            "n_weight_nonfinite": 0,
            "weight_column": "none",
            "T_years": sum(
                CYCLE_DURATIONS[str(c)] for c in complete_rows["nhanes_cycle"].dropna().unique()
            ),
        }
    weights, details = build_survey_weights(complete_rows, scheme)
    valid = weights > 0
    if valid.sum() < 2:
        raise ValueError(f"fewer than two valid weighted rows for {criteria.describe()} / {scheme}")
    fitted = _fit_weighted_transformed(values[valid], weights[valid])
    return fitted, complete_rows.loc[valid].copy(), {
        "n_complete_case_before_weight": len(complete_rows),
        "n_weight_excluded": details["n_weight_excluded"],
        "n_weight_missing": details["n_weight_missing"],
        "n_weight_nonpositive": details["n_weight_nonpositive"],
        "n_weight_nonfinite": details["n_weight_nonfinite"],
        "weight_column": details["weight_column"],
        "T_years": details["T_years"],
    }


def _score_with_fit(profiles: pd.DataFrame, fitted: ReferenceFit) -> pd.DataFrame:
    out = profiles[PROFILE_ID_COLUMNS].copy()
    transformed = reference.transform(profiles, DIRECT_MARKERS).to_numpy(dtype=float)
    valid = np.isfinite(transformed).all(axis=1)
    distances = np.full(len(profiles), np.nan)
    z = (transformed[valid] - fitted.mean) / fitted.sd
    distances[valid] = _mahalanobis_distances(z, fitted.precision)
    sorted_reference = np.sort(fitted.distances)
    percentiles = np.full(len(profiles), np.nan)
    for i in np.flatnonzero(valid):
        if np.allclose(fitted.distance_weights, 1.0):
            percentiles[i] = (
                100.0 * np.searchsorted(sorted_reference, distances[i], side="right") / len(sorted_reference)
            )
        else:
            percentiles[i] = 100.0 * fitted.distance_weights[
                fitted.distances <= distances[i]
            ].sum() / fitted.distance_weights.sum()
    out["Mahalanobis_D"] = distances
    out["Reference_percentile"] = percentiles
    out["Above_reference_P95"] = valid & (distances > fitted.percentiles["P95"])
    return out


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
    data = data.dropna(
        subset=[subject_column, "Analysis_Phase", variable_column, value_column]
    )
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
    missing_columns = [marker for marker in DIRECT_MARKERS if marker not in wide.columns]
    if missing_columns:
        raise ValueError(f"{dataset} profiles are missing direct markers: {missing_columns}")
    wide = wide.dropna(subset=DIRECT_MARKERS).reset_index(drop=True)
    return wide[PROFILE_ID_COLUMNS + DIRECT_MARKERS]


def load_crew_profiles() -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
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

    bedrest_raw_path = REPO_ROOT / "data" / "raw" / "BR_UTMB" / "Campaign01" / "CRF"
    raw = bedrest_builder.build_master_long(bedrest_raw_path)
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
    is_total_calcium_mgdl = (
        pooled["Unit"].astype(str).str.strip().str.lower().eq("mg/dl")
        & ~pooled["Variable_Raw"].astype(str).str.contains("ionized", case=False, na=False)
    )
    pooled = pooled[~calcium | is_total_calcium_mgdl]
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
        raise ValueError(f"expected 8 I4 and 9 profiles per Bed Rest route, observed {observed}")
    routes = {
        "Inspiration4": i4_wide,
        "Bed Rest Flight Chemistry": flight_wide,
        "Bed Rest pooled overlap workbook v3": pooled_wide,
    }
    return profiles, routes


def validate_unweighted_pr11(
    reference_table: pd.DataFrame,
    profiles_by_route: dict[str, pd.DataFrame],
) -> None:
    summary_path = REPO_ROOT / "output" / "exploratory" / "reference_population" / "reference_population_summary.csv"
    score_path = REPO_ROOT / "output" / "exploratory" / "reference_population" / "profile_scores_by_reference.csv"
    if not summary_path.exists() or not score_path.exists():
        raise FileNotFoundError("PR #11 unweighted benchmark outputs are required for validation")
    expected_summary = pd.read_csv(summary_path)
    expected_scores = pd.read_csv(score_path)
    expected_scores["panel"] = expected_scores["panel"].astype(str)
    for reference_id in CORE_REFERENCE_IDS:
        criteria = REFERENCE_IDS[reference_id]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            subset, _ = reference.select_reference(reference_table, criteria)
        fitted = _fit_unweighted(subset, criteria)
        expected = expected_summary[
            expected_summary["reference"].eq(criteria.describe())
            & expected_summary["panel"].astype(str).isin(("14", "14 markers"))
            & expected_summary["estimator"].eq("empirical")
        ]
        if len(expected) != 1:
            raise AssertionError(f"PR #11 summary has no unique 14-marker result for {reference_id}")
        if fitted.n != int(expected.iloc[0]["N"]) or not np.isclose(
            fitted.percentiles["P95"], float(expected.iloc[0]["P95"]), rtol=0, atol=1e-10
        ):
            raise AssertionError(f"unweighted {reference_id} reference differs from PR #11")

        for route_name in ("Inspiration4", "Bed Rest Flight Chemistry"):
            profiles = profiles_by_route[route_name].copy()
            profiles["Dataset"] = "Bed Rest" if route_name.startswith("Bed Rest") else "Inspiration4"
            observed = _score_with_fit(profiles, fitted)
            expected_route = expected_scores[
                expected_scores["reference"].eq(criteria.describe())
                & expected_scores["panel"].eq("14")
                & expected_scores["estimator"].eq("empirical")
                & expected_scores["Dataset"].eq(profiles["Dataset"].iloc[0])
            ]
            observed = observed.merge(
                expected_route[PROFILE_ID_COLUMNS + ["D"]],
                on=PROFILE_ID_COLUMNS,
                how="left",
                validate="one_to_one",
            )
            if observed["D"].isna().any() or not np.allclose(
                observed["Mahalanobis_D"], observed["D"], rtol=0, atol=1e-9
            ):
                raise AssertionError(
                    f"direct {route_name} profile scores differ from PR #11 for {reference_id}"
                )


def audit_weights_by_cycle(table: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cycle, group in table.groupby("nhanes_cycle", sort=False, dropna=False):
        cycle_name = str(cycle)
        duration = CYCLE_DURATIONS.get(cycle_name)
        if duration is None:
            raise ValueError(f"no duration defined for NHANES cycle {cycle_name!r}")
        row = {
            "Analysis_status": ANALYSIS_STATUS,
            "NHANES_cycle": cycle_name,
            "Cycle_duration_years": duration,
            "N_rows": len(group),
            "Active_weight_column": WEIGHT_COLUMNS[cycle_name],
        }
        for column in ("WTMEC2YR", "WTMECPRP", "SDMVSTRA", "SDMVPSU"):
            if column not in group:
                raise ValueError(f"required audit column {column} is missing")
            values = pd.to_numeric(group[column], errors="coerce")
            row[f"{column}_missing"] = int(values.isna().sum())
            row[f"{column}_nonpositive"] = int((values <= 0).sum())
            row[f"{column}_positive"] = int((values > 0).sum())
            row[f"{column}_positive_coverage_pct"] = 100.0 * float((values > 0).mean())
        strata = pd.to_numeric(group["SDMVSTRA"], errors="coerce")
        psu = pd.to_numeric(group["SDMVPSU"], errors="coerce")
        valid_design = strata.gt(0) & psu.gt(0)
        row["N_valid_design_ids"] = int(valid_design.sum())
        row["N_design_strata"] = int(
            group.loc[valid_design, "SDMVSTRA"].astype(str).nunique()
        )
        row["N_cycle_stratum_PSU_clusters"] = int(
            group.loc[valid_design, ["SDMVSTRA", "SDMVPSU"]]
            .drop_duplicates()
            .shape[0]
        )
        rows.append(row)
    return pd.DataFrame(rows)


def _cluster_plan(frame: pd.DataFrame) -> list[tuple[np.ndarray, np.ndarray, int]]:
    cycle = frame["nhanes_cycle"].astype(str).to_numpy()
    strata = pd.to_numeric(frame["SDMVSTRA"], errors="coerce").to_numpy(dtype=float)
    psu = pd.to_numeric(frame["SDMVPSU"], errors="coerce").to_numpy(dtype=float)
    if not (np.isfinite(strata).all() and np.isfinite(psu).all() and (strata > 0).all() and (psu > 0).all()):
        raise ValueError("PSU bootstrap requires positive, non-missing SDMVSTRA and SDMVPSU")
    keys = pd.DataFrame({"cycle": cycle, "strata": strata, "psu": psu})
    plan = []
    for _, strata_rows in keys.groupby(["cycle", "strata"], sort=True).groups.items():
        indices = np.asarray(list(strata_rows), dtype=int)
        _, inverse = np.unique(psu[indices], return_inverse=True)
        n_clusters = int(inverse.max()) + 1
        plan.append((indices, inverse, n_clusters))
    return plan


def psu_bootstrap_multiplicity(
    n_rows: int, plan: list[tuple[np.ndarray, np.ndarray, int]], rng: np.random.Generator
) -> np.ndarray:
    multiplicity = np.zeros(n_rows, dtype=float)
    for indices, cluster_indices, n_clusters in plan:
        if n_clusters == 1:
            multiplicity[indices] = 1.0
            continue
        m_h = n_clusters - 1
        draws = rng.integers(0, n_clusters, size=m_h)
        counts = np.bincount(draws, minlength=n_clusters)
        multiplicity[indices] = (n_clusters / m_h) * counts[cluster_indices]
    return multiplicity


def _fit_iid_resample(values: np.ndarray, draws: np.ndarray) -> tuple[np.ndarray, np.ndarray, float, np.ndarray, float]:
    sample = values[draws]
    n, p = sample.shape
    mean = sample.mean(axis=0)
    sd = sample.std(axis=0, ddof=1)
    if (sd <= 0).any():
        raise ValueError("iid bootstrap resample contains a constant marker")
    z = (sample - mean) / sd
    covariance = np.cov(z, rowvar=False, ddof=1)
    eigenvalues = np.linalg.eigvalsh(covariance)
    tolerance = eigenvalues.max() * p * np.finfo(float).eps
    precision = np.linalg.pinv(covariance, hermitian=True)
    distances = _mahalanobis_distances(z, precision)
    condition = (
        float(eigenvalues.max() / eigenvalues.min())
        if eigenvalues.min() > tolerance
        else float("inf")
    )
    p95 = float(np.percentile(distances, 95))
    return mean, sd, condition, precision, p95


def bootstrap_replicates(
    values: np.ndarray,
    pooled_weights: np.ndarray,
    profile_values: np.ndarray,
    *,
    method: str,
    n_iterations: int,
    seed: int,
    cluster_plan: list[tuple[np.ndarray, np.ndarray, int]] | None = None,
) -> dict[str, np.ndarray]:
    """Generate bootstrap metric draws for PSU-weighted or naive iid reference fits."""
    x = np.asarray(values, dtype=float)
    w = np.asarray(pooled_weights, dtype=float)
    crew = np.asarray(profile_values, dtype=float)
    rng = np.random.default_rng(seed)
    p95_draws = np.empty(n_iterations, dtype=float)
    condition_draws = np.empty(n_iterations, dtype=float)
    distance_draws = np.empty((n_iterations, len(crew)), dtype=float)
    for iteration in range(n_iterations):
        if method == "psu":
            if cluster_plan is None:
                raise ValueError("PSU bootstrap requires a cluster plan")
            multiplicity = psu_bootstrap_multiplicity(len(x), cluster_plan, rng)
            fit = _fit_weighted_transformed(x, w * multiplicity)
            p95_draws[iteration] = fit.percentiles["P95"]
            condition_draws[iteration] = fit.condition_number
            standardized_crew = (crew - fit.mean) / fit.sd
            distance_draws[iteration] = _mahalanobis_distances(
                standardized_crew, fit.precision
            )
        elif method == "iid":
            draws = rng.integers(0, len(x), size=len(x))
            mean, sd, condition, precision, p95 = _fit_iid_resample(x, draws)
            p95_draws[iteration] = p95
            condition_draws[iteration] = condition
            distance_draws[iteration] = _mahalanobis_distances(
                (crew - mean) / sd, precision
            )
        else:
            raise ValueError(f"unknown bootstrap method: {method}")
    return {
        "P95": p95_draws,
        "condition_number": condition_draws,
        "Mahalanobis_distance": distance_draws,
    }


def _ci(values: np.ndarray) -> tuple[float, float, float]:
    finite = np.asarray(values, dtype=float)
    finite = finite[np.isfinite(finite)]
    if not len(finite):
        return float("nan"), float("nan"), float("nan")
    lower, upper = np.percentile(finite, [2.5, 97.5])
    return float(lower), float(upper), float(upper - lower)


def run_bootstrap_comparisons(
    reference_table: pd.DataFrame,
    profiles: pd.DataFrame,
    fitted_by_reference: dict[tuple[str, str], ReferenceFit],
) -> pd.DataFrame:
    rows = []
    method_names = {
        "psu": "stratified_psu_cluster_nchs_pooled",
        "iid": "naive_iid_unweighted",
    }
    for reference_id in ("R2", "R7"):
        criteria = REFERENCE_IDS[reference_id]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            selected, _ = reference.select_reference(reference_table, criteria)
        transformed_frame = reference.transform(selected, DIRECT_MARKERS)
        transformed = transformed_frame.to_numpy(dtype=float)
        complete = np.isfinite(transformed).all(axis=1)
        complete_rows = selected.loc[complete].copy()
        transformed = transformed[complete]
        pooled_weights, weight_details = build_survey_weights(complete_rows, "nchs_pooled")
        weighted_valid = pooled_weights > 0
        weighted_rows = complete_rows.loc[weighted_valid].copy()
        weighted_values = transformed[weighted_valid]
        weighted_weights = pooled_weights[weighted_valid]
        design_values = weighted_rows[["SDMVSTRA", "SDMVPSU"]].apply(
            pd.to_numeric, errors="coerce"
        )
        valid_design = (
            design_values.notna().all(axis=1)
            & design_values.gt(0).all(axis=1)
        ).to_numpy()
        if not valid_design.all():
            weighted_rows = weighted_rows.loc[valid_design].copy()
            weighted_values = weighted_values[valid_design]
            weighted_weights = weighted_weights[valid_design]
        if not len(weighted_rows):
            raise ValueError(f"no valid survey design rows for {reference_id} bootstrap")
        plan = _cluster_plan(weighted_rows)
        profiles_transformed = reference.transform(profiles, DIRECT_MARKERS).to_numpy(dtype=float)
        profile_valid = np.isfinite(profiles_transformed).all(axis=1)
        if not profile_valid.all():
            raise ValueError("all crew profiles must be complete for bootstrap scoring")
        profiles_transformed = profiles_transformed
        fitted_psu = fitted_by_reference[(reference_id, "nchs_pooled")]
        fitted_iid = fitted_by_reference[(reference_id, "unweighted")]

        for method in ("psu", "iid"):
            print(f"Bootstrap {reference_id}: {method_names[method]} ({N_ITERATIONS} iterations)")
            if method == "psu":
                draws = bootstrap_replicates(
                    weighted_values,
                    weighted_weights,
                    profiles_transformed,
                    method="psu",
                    n_iterations=N_ITERATIONS,
                    seed=BOOTSTRAP_SEED,
                    cluster_plan=plan,
                )
                point_fit = fitted_psu
            else:
                draws = bootstrap_replicates(
                    transformed,
                    np.ones(len(transformed)),
                    profiles_transformed,
                    method="iid",
                    n_iterations=N_ITERATIONS,
                    seed=BOOTSTRAP_SEED,
                )
                point_fit = fitted_iid
            method_name = method_names[method]
            common = {
                "Analysis_status": ANALYSIS_STATUS,
                "Reference_ID": reference_id,
                "Reference": criteria.describe(),
                "Bootstrap_method": method_name,
                "Seed": BOOTSTRAP_SEED,
                "N_iterations": N_ITERATIONS,
                "N_reference": len(weighted_rows) if method == "psu" else len(transformed),
                "N_effective_reference": (
                    kish_effective_sample_size(weighted_weights)
                    if method == "psu"
                    else float(len(transformed))
                ),
                "N_strata": len(plan) if method == "psu" else np.nan,
                "N_PSU_clusters": sum(group[2] for group in plan) if method == "psu" else np.nan,
                "N_weight_excluded": weight_details["n_weight_excluded"] if method == "psu" else 0,
                "N_design_excluded": int((~valid_design).sum()) if method == "psu" else 0,
            }
            for metric in ("P95", "condition_number"):
                lower, upper, width = _ci(draws[metric])
                rows.append(
                    {
                        **common,
                        "Metric": metric,
                        "Profile_ID": "",
                        "Point_estimate": point_fit.percentiles["P95"]
                        if metric == "P95"
                        else point_fit.condition_number,
                        "CI95_lower": lower,
                        "CI95_upper": upper,
                        "CI95_width": width,
                    }
                )
            point_scores = _score_with_fit(profiles, point_fit)
            for index, profile in profiles.reset_index(drop=True).iterrows():
                lower, upper, width = _ci(draws["Mahalanobis_distance"][:, index])
                profile_id = "|".join(
                    str(profile[column]) for column in PROFILE_ID_COLUMNS
                )
                rows.append(
                    {
                        **common,
                        "Metric": "Mahalanobis_distance",
                        "Profile_ID": profile_id,
                        "Point_estimate": float(point_scores.iloc[index]["Mahalanobis_D"]),
                        "CI95_lower": lower,
                        "CI95_upper": upper,
                        "CI95_width": width,
                    }
                )
    return pd.DataFrame(rows)


def _plot_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8,
            "axes.titlesize": 9,
            "axes.labelsize": 8,
            "xtick.labelsize": 7,
            "ytick.labelsize": 7,
            "legend.fontsize": 7,
            "figure.dpi": 120,
            "savefig.dpi": 300,
        }
    )


def make_figure1(summary: pd.DataFrame, bootstrap: pd.DataFrame, path: Path) -> None:
    _plot_style()
    references = list(REFERENCE_IDS)
    schemes = list(WEIGHT_SCHEMES)
    colors = {
        "unweighted": OKABE_ITO["black"],
        "nchs_pooled": OKABE_ITO["blue"],
        "equal_cycle_weighted": OKABE_ITO["green"],
    }
    fig, axes = plt.subplots(1, 3, figsize=(13.2, 4.4))
    fig.subplots_adjust(left=0.07, right=0.99, top=0.79, bottom=0.23, wspace=0.28)
    x = np.arange(len(references))
    width = 0.24
    metrics = [
        ("P95", "Empirical Mahalanobis P95 (dimensionless)"),
        ("condition_number", "Condition number (dimensionless)"),
        ("N_eff", "Kish effective sample size (records)"),
    ]
    for ax, (metric, ylabel) in zip(axes, metrics):
        for offset, scheme in enumerate(schemes):
            part = summary[summary["Weighting_scheme"].eq(scheme)].set_index("Reference_ID")
            values = [float(part.loc[reference_id, metric]) for reference_id in references]
            centers = x + (offset - 1) * width
            ax.bar(
                centers,
                values,
                width=width,
                color=colors[scheme],
                edgecolor="white",
                linewidth=0.5,
                label=scheme.replace("_", " "),
                zorder=2,
            )
            if metric == "P95" and scheme == "nchs_pooled":
                for index, reference_id in enumerate(references):
                    if reference_id not in {"R2", "R7"}:
                        continue
                    record = bootstrap[
                        bootstrap["Reference_ID"].eq(reference_id)
                        & bootstrap["Bootstrap_method"].eq("stratified_psu_cluster_nchs_pooled")
                        & bootstrap["Metric"].eq("P95")
                    ].iloc[0]
                    center = centers[index]
                    ax.errorbar(
                        center,
                        values[index],
                        yerr=[
                            [values[index] - record["CI95_lower"]],
                            [record["CI95_upper"] - values[index]],
                        ],
                        fmt="none",
                        ecolor=OKABE_ITO["vermillion"],
                        capsize=2.5,
                        linewidth=1,
                        zorder=4,
                    )
        ax.set_ylabel(ylabel)
        ax.set_xticks(x)
        ax.set_xticklabels(references)
        ax.set_xlabel("Reference group")
        ax.grid(axis="y", color="#D9D9D9", linewidth=0.6, zorder=0)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_title("Reference distance threshold")
    axes[1].set_title("Covariance conditioning")
    axes[2].set_title("Effective sample size")
    scheme_handles, scheme_labels = axes[0].get_legend_handles_labels()
    scheme_handles.append(
        plt.Line2D(
            [0],
            [0],
            color=OKABE_ITO["vermillion"],
            marker="_",
            linestyle="none",
            label="PSU 95% CI (NCHS R2/R7)",
        )
    )
    scheme_labels.append("PSU 95% CI (NCHS R2/R7)")
    fig.legend(
        scheme_handles,
        scheme_labels,
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.91),
        ncol=4,
    )
    fig.suptitle(
        "Survey weighting changes 14-marker NHANES reference summaries",
        fontsize=11,
        fontweight="bold",
    )
    complete_n = (
        summary[summary["Weighting_scheme"].eq("unweighted")]
        .set_index("Reference_ID")["N"]
        .to_dict()
    )
    fig.text(
        0.5,
        0.055,
        "Complete-case N: "
        + "; ".join(f"{reference_id}={complete_n[reference_id]:,}" for reference_id in references),
        ha="center",
        va="bottom",
        fontsize=6.5,
        color="#555555",
    )
    fig.text(
        0.99,
        0.015,
        ANALYSIS_STATUS,
        ha="right",
        va="bottom",
        fontsize=7,
        color="#555555",
    )
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def make_figure2(
    profiles: pd.DataFrame,
    scores: pd.DataFrame,
    bootstrap: pd.DataFrame,
    summary: pd.DataFrame,
    path: Path,
) -> None:
    _plot_style()
    references = ("R2", "R7")
    datasets = [
        "Bed Rest Flight Chemistry",
        "Bed Rest pooled overlap workbook v3",
        "Inspiration4",
    ]
    dataset_colors = {
        "Bed Rest Flight Chemistry": OKABE_ITO["orange"],
        "Bed Rest pooled overlap workbook v3": OKABE_ITO["green"],
        "Inspiration4": OKABE_ITO["purple"],
    }
    phase_markers = {
        "Pre-BR": "o",
        "In-BR": "s",
        "Post-BR": "^",
        "Preflight": "D",
        "Postflight": "v",
    }
    labels = {
        "Bed Rest Flight Chemistry": "Flight Chemistry\n(n=9)",
        "Bed Rest pooled overlap workbook v3": "Pooled overlap v3\n(n=9)",
        "Inspiration4": "Inspiration4\n(n=8)",
    }
    fig, axes = plt.subplots(2, 1, figsize=(13.2, 8.2), sharex=True)
    fig.subplots_adjust(left=0.12, right=0.99, top=0.76, bottom=0.14, hspace=0.30)
    x_centers = np.arange(len(datasets)) * 2.5
    offset = 0.22
    jitter = np.linspace(-0.07, 0.07, 9)
    for ax, reference_id in zip(axes, references):
        ref_rows = scores[scores["Reference_ID"].eq(reference_id)]
        p95 = {}
        for scheme, linestyle, color in (
            ("unweighted", "-", OKABE_ITO["black"]),
            ("nchs_pooled", "--", OKABE_ITO["blue"]),
        ):
            result = summary[
                summary["Reference_ID"].eq(reference_id)
                & summary["Weighting_scheme"].eq(scheme)
            ].iloc[0]
            p95[scheme] = float(result["P95"])
            ax.axhline(
                p95[scheme],
                linestyle=linestyle,
                linewidth=1.1,
                color=color,
                label=f"{scheme.replace('_', ' ')} P95",
                zorder=1,
            )
        weighted_p95 = bootstrap[
            bootstrap["Reference_ID"].eq(reference_id)
            & bootstrap["Bootstrap_method"].eq("stratified_psu_cluster_nchs_pooled")
            & bootstrap["Metric"].eq("P95")
        ].iloc[0]
        ax.axhspan(
            weighted_p95["CI95_lower"],
            weighted_p95["CI95_upper"],
            color=OKABE_ITO["blue"],
            alpha=0.10,
            label="NCHS-pooled P95 PSU 95% CI",
            zorder=0,
        )

        for dataset_index, dataset in enumerate(datasets):
            part = profiles[profiles["Dataset"].eq(dataset)].reset_index(drop=True)
            base_x = x_centers[dataset_index]
            profile_d = {}
            for scheme_index, scheme in enumerate(("unweighted", "nchs_pooled")):
                pos = base_x + (-offset if scheme_index == 0 else offset)
                score_part = ref_rows[ref_rows["Weighting_scheme"].eq(scheme)]
                score_part = score_part[score_part["Dataset"].eq(dataset)].set_index(
                    ["Subject_ID", "Analysis_Phase"]
                )
                if scheme == "nchs_pooled":
                    ci_part = bootstrap[
                        bootstrap["Reference_ID"].eq(reference_id)
                        & bootstrap["Bootstrap_method"].eq(
                            "stratified_psu_cluster_nchs_pooled"
                        )
                        & bootstrap["Metric"].eq("Mahalanobis_distance")
                    ].copy()
                    ci_part["Dataset"] = ci_part["Profile_ID"].str.split("|").str[0]
                    ci_part["Subject_ID"] = ci_part["Profile_ID"].str.split("|").str[1]
                    ci_part["Analysis_Phase"] = ci_part["Profile_ID"].str.split("|").str[2]
                    ci_part = ci_part[ci_part["Dataset"].eq(dataset)].set_index(
                        ["Subject_ID", "Analysis_Phase"]
                    )
                for point_index, profile in part.iterrows():
                    key = (profile["Subject_ID"], profile["Analysis_Phase"])
                    score = score_part.loc[key]
                    x_point = pos + jitter[point_index]
                    distance = float(score["Mahalanobis_D"])
                    profile_d[(profile["Subject_ID"], profile["Analysis_Phase"], scheme)] = (
                        x_point,
                        distance,
                    )
                    marker = phase_markers[profile["Analysis_Phase"]]
                    if scheme == "unweighted":
                        ax.scatter(
                            x_point,
                            distance,
                            marker=marker,
                            s=25,
                            facecolors="none",
                            edgecolors=dataset_colors[dataset],
                            linewidths=1,
                            zorder=4,
                        )
                    else:
                        ci = ci_part.loc[key]
                        ax.errorbar(
                            x_point,
                            distance,
                            yerr=[
                                [max(0.0, distance - float(ci["CI95_lower"]))],
                                [max(0.0, float(ci["CI95_upper"]) - distance)],
                            ],
                            fmt=marker,
                            markersize=4.5,
                            markerfacecolor=dataset_colors[dataset],
                            markeredgecolor="white",
                            markeredgewidth=0.4,
                            ecolor=dataset_colors[dataset],
                            elinewidth=0.7,
                            capsize=1.5,
                            zorder=5,
                        )
            for profile in part.itertuples(index=False):
                key = (profile.Subject_ID, profile.Analysis_Phase)
                left = profile_d[(*key, "unweighted")]
                right = profile_d[(*key, "nchs_pooled")]
                ax.plot(
                    [left[0], right[0]],
                    [left[1], right[1]],
                    color=dataset_colors[dataset],
                    alpha=0.25,
                    linewidth=0.55,
                    zorder=2,
                )
        title = (
            "A. R2 — Adults 18–64, non-pregnant"
            if reference_id == "R2"
            else "B. R7 — Healthy adults 20+, non-pregnant (no reported condition)"
        )
        ax.set_title(title, loc="left")
        ax.grid(axis="y", color="#D9D9D9", linewidth=0.6, zorder=0)
        ax.spines[["top", "right"]].set_visible(False)
    fig.supylabel("14-marker Mahalanobis distance (dimensionless)", x=0.035)
    axes[-1].set_xticks(x_centers)
    axes[-1].set_xticklabels([labels[dataset] for dataset in datasets])
    axes[-1].set_xlim(-0.85, x_centers[-1] + 0.85)
    axes[-1].set_xlabel(
        "Crew profile route (each group: left = unweighted; right = NCHS pooled)"
    )
    route_handles = [
        plt.Line2D(
            [0],
            [0],
            marker="o",
            linestyle="none",
            markerfacecolor=dataset_colors[name],
            markeredgecolor="white",
            label=labels[name].replace("\n", " "),
        )
        for name in datasets
    ]
    phase_handles = [
        plt.Line2D(
            [0],
            [0],
            marker=marker,
            linestyle="none",
            markerfacecolor="#777777",
            markeredgecolor="#777777",
            label=phase,
        )
        for phase, marker in phase_markers.items()
    ]
    scheme_handles = [
        plt.Line2D(
            [0],
            [0],
            color=OKABE_ITO["black"],
            linestyle="-",
            linewidth=1.2,
            label="Unweighted P95",
        ),
        plt.Line2D(
            [0],
            [0],
            color=OKABE_ITO["blue"],
            linestyle="--",
            linewidth=1.2,
            label="NCHS pooled P95",
        ),
        plt.Line2D(
            [0],
            [0],
            marker="o",
            linestyle="none",
            markerfacecolor="none",
            markeredgecolor="#555555",
            label="Open = Unweighted",
        ),
        plt.Line2D(
            [0],
            [0],
            marker="o",
            linestyle="none",
            markerfacecolor="#555555",
            markeredgecolor="white",
            label="Filled = NCHS pooled (±95% PSU CI)",
        ),
    ]
    fig.legend(
        handles=route_handles + phase_handles + scheme_handles,
        frameon=False,
        ncol=4,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.91),
    )
    fig.suptitle(
        "Survey weighting shifts Bed Rest and Inspiration4 profile distances",
        fontsize=11,
        fontweight="bold",
    )
    fig.text(
        0.99,
        0.015,
        ANALYSIS_STATUS,
        ha="right",
        va="bottom",
        fontsize=7,
        color="#555555",
    )
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def run_analysis() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    output_dir = REPO_ROOT / "output" / "exploratory" / "bsa_weighting_sensitivity"
    output_dir.mkdir(parents=True, exist_ok=True)
    reference_path = (
        REPO_ROOT
        / "output"
        / "exploratory"
        / "nhanes_reference"
        / "nhanes_reference_linked.csv.gz"
    )
    if not reference_path.exists():
        raise FileNotFoundError(f"required PR #11 linked reference not found: {reference_path}")
    reference_table = pd.read_csv(reference_path, low_memory=False)
    weight_audit = audit_weights_by_cycle(reference_table)

    profiles, routes = load_crew_profiles()
    validate_unweighted_pr11(reference_table, routes)

    summaries = []
    scores = []
    fitted_by_reference: dict[tuple[str, str], ReferenceFit] = {}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", UserWarning)
        for reference_id, criteria in REFERENCE_IDS.items():
            subset, _ = reference.select_reference(reference_table, criteria)
            for scheme in WEIGHT_SCHEMES:
                fitted, fit_rows, details = fit_reference_scheme(subset, criteria, scheme)
                fitted_by_reference[(reference_id, scheme)] = fitted
                scored = _score_with_fit(profiles, fitted)
                scored.insert(0, "Weighting_scheme", scheme)
                scored.insert(0, "Reference", criteria.describe())
                scored.insert(0, "Reference_ID", reference_id)
                scored.insert(0, "Analysis_status", ANALYSIS_STATUS)
                scored["Source_route"] = scored["Dataset"]
                scores.append(scored)
                route_counts = (
                    scored.groupby("Dataset")["Above_reference_P95"].sum().astype(int).to_dict()
                )
                summaries.append(
                    {
                        "Analysis_status": ANALYSIS_STATUS,
                        "Reference_ID": reference_id,
                        "Reference": criteria.describe(),
                        "Weighting_scheme": scheme,
                        "N_complete_case_before_weight": details["n_complete_case_before_weight"],
                        "N": fitted.n,
                        "N_weight_excluded": details["n_weight_excluded"],
                        "N_weight_missing": details["n_weight_missing"],
                        "N_weight_nonpositive": details["n_weight_nonpositive"],
                        "N_weight_nonfinite": details["n_weight_nonfinite"],
                        "Weight_columns": details["weight_column"],
                        "T_years": details["T_years"],
                        "N_eff": fitted.n_eff,
                        "condition_number": fitted.condition_number,
                        "min_eig": fitted.min_eigenvalue,
                        "P50": fitted.percentiles["P50"],
                        "P95": fitted.percentiles["P95"],
                        "P99": fitted.percentiles["P99"],
                        "Bed_Rest_Flight_Chemistry_exceedances": route_counts.get(
                            "Bed Rest Flight Chemistry", 0
                        ),
                        "Bed_Rest_pooled_overlap_v3_exceedances": route_counts.get(
                            "Bed Rest pooled overlap workbook v3", 0
                        ),
                        "Inspiration4_exceedances": route_counts.get("Inspiration4", 0),
                    }
                )
        for item in caught:
            print(f"Reference-selection warning: {item.message}")

    summary = pd.DataFrame(summaries)
    scores_frame = pd.concat(scores, ignore_index=True)
    bootstrap = run_bootstrap_comparisons(
        reference_table, profiles, fitted_by_reference
    )

    summary.to_csv(output_dir / "weighted_reference_summary.csv", index=False)
    scores_frame.to_csv(output_dir / "crew_scores_weighted_vs_unweighted.csv", index=False)
    weight_audit.to_csv(output_dir / "weight_audit_by_cycle.csv", index=False)
    bootstrap.to_csv(output_dir / "bootstrap_ci_psu_vs_iid.csv", index=False)
    make_figure1(
        summary,
        bootstrap,
        output_dir / "figure1_weighting_reference_sensitivity.png",
    )
    make_figure2(
        profiles,
        scores_frame,
        bootstrap,
        summary,
        output_dir / "figure2_crew_distances_weighted_vs_unweighted.png",
    )

    print("\nReference summary (R0-R7):")
    display_columns = [
        "Reference_ID",
        "Weighting_scheme",
        "N",
        "N_eff",
        "condition_number",
        "P95",
        "Bed_Rest_Flight_Chemistry_exceedances",
        "Bed_Rest_pooled_overlap_v3_exceedances",
        "Inspiration4_exceedances",
    ]
    print(summary[display_columns].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\nMedian bootstrap CI widths (distance width is median across crew profiles):")
    widths = (
        bootstrap.groupby(["Reference_ID", "Metric", "Bootstrap_method"])["CI95_width"]
        .median()
        .unstack("Bootstrap_method")
    )
    print(widths.to_string(float_format=lambda x: f"{x:.3f}"))
    print(f"\nWrote outputs to {output_dir.relative_to(REPO_ROOT)}")
    return summary, scores_frame, bootstrap, weight_audit


if __name__ == "__main__":
    run_analysis()
