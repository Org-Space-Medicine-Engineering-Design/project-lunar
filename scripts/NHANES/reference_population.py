#!/usr/bin/env python3
"""
Dynamic NHANES reference population for the LUNAR Mahalanobis distance.

Exploratory / post-submission. A distance describes how far a profile sits from a
chosen reference population; it is not a diagnosis, a disease probability or a
causal effect.

Instead of one fixed reference, the user states eligibility criteria
(`ReferenceCriteria`) and the module refits everything that depends on them:
- marker means and standard deviations (after the LUNAR log transform),
- the covariance matrix of the standardized markers and its inverse,
- the condition number and rank of that matrix,
- the empirical distribution of the reference's own distances (P50/P90/P95/P99),
  in-sample and, optionally, on held-out calibration splits.

Profiles (participant-phase rows) are then scored against that fitted reference.

Python use:
    from reference_population import ReferenceCriteria, select_reference, fit_reference
    crit = ReferenceCriteria(age_min=25, age_max=55, sex="both", pregnancy="exclude",
                             exclude_conditions=("diabetes", "hypertension"))
    subset, audit = select_reference(table, crit)
    model = fit_reference(subset, panel="14")
    scores = model.score(profiles)

Command line:
    python scripts/NHANES/reference_population.py --reference nhanes_reference_linked.csv.gz \
        --age-min 18 --age-max 64 --sex both --pregnancy exclude --panel 14 \
        [--exclude-conditions diabetes,hypertension] [--profiles sample_phase_profiles.csv] \
        --out output/exploratory/reference_population/adults_18_64
"""
from __future__ import annotations

import argparse
import json
import warnings
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

DIRECT_14 = [
    "ALBUMIN", "ALKALINE PHOSPHATASE", "ALT", "AST", "BILIRUBIN; TOTAL", "CALCIUM",
    "CARBON DIOXIDE", "CHLORIDE", "CREATININE", "GLUCOSE", "POTASSIUM", "PROTEIN; TOTAL",
    "SODIUM", "BUN",
]
DERIVED_3 = ["GLOBULIN", "ALBUMIN/GLOBULIN RATIO", "BUN/CREATININE RATIO"]
PANELS = {"14": DIRECT_14, "17": DIRECT_14 + DERIVED_3}
LOG_MARKERS = {"ALKALINE PHOSPHATASE", "ALT", "AST", "BILIRUBIN; TOTAL", "CREATININE", "GLUCOSE",
               "BUN", "BUN/CREATININE RATIO"}
PERCENTILES = (50, 90, 95, 99)
SEX_VALUES = {"both", "male", "female"}
PREGNANCY_VALUES = {"include", "exclude", "only"}
UNKNOWN_POLICY = {"keep", "drop"}


@dataclass(frozen=True)
class ReferenceCriteria:
    """User-defined eligibility for the NHANES reference population.

    age_min / age_max are inclusive, in completed years (NHANES RIDAGEYR; top-coded at
    80 or 85 depending on the cycle). pregnancy: "include", "exclude" (drop RIDEXPRG == 1)
    or "only". exclude_conditions lists columns built by nhanes_reference_builder
    (yes/no/unknown); a participant is dropped if any listed condition is "yes".
    unknown_conditions decides what happens to "unknown" for a listed condition; if a
    listed condition is "unknown" for every row, select_reference raises a UserWarning.
    cycles, if given, restricts the reference to those NHANES cycles.
    """
    age_min: float | None = None
    age_max: float | None = None
    sex: str = "both"
    pregnancy: str = "include"
    exclude_conditions: tuple[str, ...] = ()
    unknown_conditions: str = "keep"
    cycles: tuple[str, ...] | None = None
    label: str = ""

    def __post_init__(self):
        if self.sex not in SEX_VALUES:
            raise ValueError(f"sex must be one of {sorted(SEX_VALUES)}")
        if self.pregnancy not in PREGNANCY_VALUES:
            raise ValueError(f"pregnancy must be one of {sorted(PREGNANCY_VALUES)}")
        if self.unknown_conditions not in UNKNOWN_POLICY:
            raise ValueError(f"unknown_conditions must be one of {sorted(UNKNOWN_POLICY)}")
        if self.age_min is not None and self.age_max is not None and self.age_min > self.age_max:
            raise ValueError("age_min is greater than age_max")

    def describe(self) -> str:
        if self.label:
            return self.label
        parts = []
        if self.age_min is not None or self.age_max is not None:
            parts.append(f"age {self.age_min if self.age_min is not None else 'any'}-"
                         f"{self.age_max if self.age_max is not None else 'any'}")
        parts.append(f"sex {self.sex}")
        parts.append(f"pregnancy {self.pregnancy}")
        if self.exclude_conditions:
            parts.append("excluding " + "/".join(self.exclude_conditions))
        if self.cycles:
            parts.append("cycles " + ",".join(self.cycles))
        return ", ".join(parts)


def select_reference(table: pd.DataFrame, criteria: ReferenceCriteria) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply the criteria in a fixed order and return (subset, step-by-step audit)."""
    df = table
    audit = [{"step": "linked reference rows", "rows_removed": 0, "rows_left": len(df)}]

    def step(name: str, keep: pd.Series):
        nonlocal df
        removed = int((~keep).sum())
        df = df.loc[keep]
        audit.append({"step": name, "rows_removed": removed, "rows_left": len(df)})

    needs_demo = (criteria.age_min is not None or criteria.age_max is not None
                  or criteria.sex != "both" or criteria.pregnancy != "include")
    if needs_demo:
        if "AGE" not in df or "SEX" not in df:
            raise ValueError("demographic criteria need AGE and SEX columns (run nhanes_reference_builder)")
        step("drop rows without linked demographics", df["AGE"].notna() & df["SEX"].notna())
    if criteria.cycles:
        step(f"cycles in {list(criteria.cycles)}", df["nhanes_cycle"].isin(criteria.cycles))
    if criteria.age_min is not None:
        step(f"age >= {criteria.age_min}", df["AGE"] >= criteria.age_min)
    if criteria.age_max is not None:
        step(f"age <= {criteria.age_max}", df["AGE"] <= criteria.age_max)
    if criteria.sex != "both":
        step(f"sex == {criteria.sex}", df["SEX"].astype(str).str.lower().eq(criteria.sex))
    if criteria.pregnancy != "include":
        preg = df["PREGNANT"].fillna(False).astype(bool)
        step("exclude pregnant (RIDEXPRG == 1)" if criteria.pregnancy == "exclude" else "pregnant only",
             ~preg if criteria.pregnancy == "exclude" else preg)
    for cond in criteria.exclude_conditions:
        if cond not in df.columns:
            raise ValueError(f"condition '{cond}' is not a column of the reference table")
        status = df[cond].fillna("unknown").astype(str)
        n_unknown = int(status.eq("unknown").sum())
        if len(df) and n_unknown == len(df):
            effect = ("every row is dropped" if criteria.unknown_conditions == "drop"
                      else "this filter removes nobody and the reference is NOT screened for it")
            warnings.warn(f"condition '{cond}' is 'unknown' for all {len(df)} rows; {effect}",
                          UserWarning, stacklevel=2)
        step(f"exclude {cond} == yes", status.ne("yes"))
        if criteria.unknown_conditions == "drop":
            step(f"exclude {cond} unknown", df[cond].fillna("unknown").astype(str).ne("unknown"))
        elif n_unknown:
            step(f"keep {cond} unknown (n={n_unknown})", pd.Series(True, index=df.index))
    return df.copy(), pd.DataFrame(audit)


def transform(values: pd.DataFrame, panel: list[str]) -> pd.DataFrame:
    x = values[panel].apply(pd.to_numeric, errors="coerce").astype(float)
    for m in LOG_MARKERS.intersection(panel):
        x[m] = np.log(x[m].where(x[m] > 0))
    return x


def _covariance(z: np.ndarray, estimator: str) -> np.ndarray:
    if estimator == "empirical":
        return np.cov(z, rowvar=False, ddof=1)
    if estimator == "ledoit_wolf":
        from sklearn.covariance import LedoitWolf
        return LedoitWolf().fit(z).covariance_
    if estimator == "mcd":
        from sklearn.covariance import MinCovDet
        return MinCovDet(random_state=42).fit(z).covariance_
    raise ValueError("estimator must be empirical, ledoit_wolf or mcd")


@dataclass
class ReferenceModel:
    criteria: ReferenceCriteria
    panel: list[str]
    estimator: str
    n: int
    mean: pd.Series
    sd: pd.Series
    covariance: pd.DataFrame
    precision: pd.DataFrame
    condition_number: float
    rank: int
    min_eigenvalue: float
    self_distances: np.ndarray = field(repr=False)
    percentiles: dict = field(default_factory=dict)
    heldout: dict = field(default_factory=dict)

    def distances(self, values: pd.DataFrame) -> np.ndarray:
        z = ((transform(values, self.panel) - self.mean) / self.sd).to_numpy()
        d2 = np.einsum("ij,jk,ik->i", z, self.precision.to_numpy(), z)
        return np.sqrt(np.clip(d2, 0, None))

    def score(self, profiles: pd.DataFrame, id_columns: list[str] | None = None) -> pd.DataFrame:
        ids = id_columns or [c for c in profiles.columns if c not in self.panel]
        out = profiles[ids].copy()
        ok = transform(profiles, self.panel).notna().all(axis=1)
        d = np.full(len(profiles), np.nan)
        d[ok.to_numpy()] = self.distances(profiles.loc[ok])
        out["D"] = d
        ref = np.sort(self.self_distances)
        out["empirical_percentile"] = np.where(ok, 100.0 * np.searchsorted(ref, d, side="right") / len(ref), np.nan)
        out["above_P95"] = np.where(ok, d > self.percentiles["P95"], False)
        return out

    def summary(self) -> dict:
        s = {"reference": self.criteria.describe(), "panel": f"{len(self.panel)} markers",
             "estimator": self.estimator, "N": self.n, "condition_number": self.condition_number,
             "rank": f"{self.rank}/{len(self.panel)}", "min_eigenvalue": self.min_eigenvalue}
        s.update(self.percentiles)
        s.update(self.heldout)
        return s

    def to_json(self, path: Path) -> None:
        payload = {"criteria": asdict(self.criteria), "summary": self.summary(),
                   "mean_transformed": self.mean.to_dict(), "sd_transformed": self.sd.to_dict(),
                   "covariance_standardized": self.covariance.values.tolist(), "markers": self.panel,
                   "log_transformed_markers": sorted(LOG_MARKERS.intersection(self.panel))}
        path.write_text(json.dumps(payload, indent=1, default=float))


def fit_reference(subset: pd.DataFrame, criteria: ReferenceCriteria | None = None, panel: str | list[str] = "14",
                  estimator: str = "empirical", heldout_splits: int = 0, seed: int = 42,
                  min_n: int | None = None) -> ReferenceModel:
    """Fit mean, SD, covariance and empirical percentiles on the selected rows.

    A covariance with rank < number of markers (the 17-marker panel with re-derived
    globulin and BUN/Cr is exactly singular) is inverted with the Moore-Penrose
    pseudo-inverse and flagged by `rank`; such a reference should not be used for the
    primary analysis.
    """
    markers = PANELS[panel] if isinstance(panel, str) else list(panel)
    x = transform(subset, markers).dropna()
    n, p = x.shape
    floor = min_n if min_n is not None else 10 * p
    if n < floor:
        raise ValueError(f"only {n} complete reference rows for {p} markers (minimum {floor})")
    mean, sd = x.mean(), x.std(ddof=1)
    if (sd <= 0).any():
        raise ValueError(f"constant markers in this reference: {list(sd.index[sd <= 0])}")
    z = ((x - mean) / sd).to_numpy()
    cov = _covariance(z, estimator)
    eig = np.linalg.eigvalsh(cov)
    tol = eig.max() * p * np.finfo(float).eps
    rank = int((eig > tol).sum())
    prec = np.linalg.pinv(cov, hermitian=True)
    d = np.sqrt(np.clip(np.einsum("ij,jk,ik->i", z, prec, z), 0, None))
    model = ReferenceModel(
        criteria=criteria or ReferenceCriteria(), panel=markers, estimator=estimator, n=n,
        mean=mean, sd=sd, covariance=pd.DataFrame(cov, index=markers, columns=markers),
        precision=pd.DataFrame(prec, index=markers, columns=markers),
        condition_number=float(eig.max() / eig.min()) if eig.min() > tol else float("inf"),
        rank=rank, min_eigenvalue=float(eig.min()), self_distances=d,
        percentiles={f"P{q}": float(np.percentile(d, q)) for q in PERCENTILES},
    )
    if heldout_splits:
        model.heldout = heldout_calibration(x, markers, estimator, heldout_splits, seed)
    return model


def heldout_calibration(x: pd.DataFrame, markers: list[str], estimator: str, splits: int, seed: int) -> dict:
    """Fit on 50%, set P95 on 25%, count exceedance on the other 25% (expected about 5%)."""
    rng = np.random.default_rng(seed)
    rates, p95s = [], []
    for _ in range(splits):
        idx = rng.permutation(len(x))
        a, b = int(0.5 * len(x)), int(0.75 * len(x))
        tr, ca, te = x.iloc[idx[:a]], x.iloc[idx[a:b]], x.iloc[idx[b:]]
        mu, sd = tr.mean(), tr.std(ddof=1)
        prec = np.linalg.pinv(_covariance(((tr - mu) / sd).to_numpy(), estimator), hermitian=True)

        def dist(frame):
            z = ((frame - mu) / sd).to_numpy()
            return np.sqrt(np.clip(np.einsum("ij,jk,ik->i", z, prec, z), 0, None))
        p95 = np.percentile(dist(ca), 95)
        rates.append(float((dist(te) > p95).mean() * 100))
        p95s.append(float(p95))
    return {"heldout_splits": splits, "heldout_P95_min": min(p95s), "heldout_P95_max": max(p95s),
            "heldout_exceedance_pct_min": min(rates), "heldout_exceedance_pct_max": max(rates)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reference", type=Path, required=True, help="output of nhanes_reference_builder.py")
    ap.add_argument("--age-min", type=float)
    ap.add_argument("--age-max", type=float)
    ap.add_argument("--sex", default="both", choices=sorted(SEX_VALUES))
    ap.add_argument("--pregnancy", default="include", choices=sorted(PREGNANCY_VALUES))
    ap.add_argument("--exclude-conditions", default="", help="comma-separated condition columns")
    ap.add_argument("--unknown-conditions", default="keep", choices=sorted(UNKNOWN_POLICY))
    ap.add_argument("--cycles", default="", help="comma-separated NHANES cycles, e.g. 2009-2010,2011-2012")
    ap.add_argument("--panel", default="14", choices=sorted(PANELS))
    ap.add_argument("--estimator", default="empirical", choices=["empirical", "ledoit_wolf", "mcd"])
    ap.add_argument("--heldout-splits", type=int, default=0)
    ap.add_argument("--profiles", type=Path, help="CSV of participant-phase profiles to score")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    crit = ReferenceCriteria(
        age_min=a.age_min, age_max=a.age_max, sex=a.sex, pregnancy=a.pregnancy,
        exclude_conditions=tuple(c for c in a.exclude_conditions.split(",") if c),
        unknown_conditions=a.unknown_conditions, cycles=tuple(c for c in a.cycles.split(",") if c) or None)
    table = pd.read_csv(a.reference, low_memory=False)
    subset, audit = select_reference(table, crit)
    model = fit_reference(subset, crit, a.panel, a.estimator, a.heldout_splits)
    a.out.mkdir(parents=True, exist_ok=True)
    audit.to_csv(a.out / "selection_audit.csv", index=False)
    pd.DataFrame([model.summary()]).to_csv(a.out / "reference_summary.csv", index=False)
    model.to_json(a.out / "reference_parameters.json")
    print(audit.to_string(index=False))
    print(pd.Series(model.summary()).to_string())
    if a.profiles:
        scores = model.score(pd.read_csv(a.profiles))
        scores.to_csv(a.out / "profile_scores.csv", index=False)
        print(scores.to_string(index=False))


if __name__ == "__main__":
    main()
