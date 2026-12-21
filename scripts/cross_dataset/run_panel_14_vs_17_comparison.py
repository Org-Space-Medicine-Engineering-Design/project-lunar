#!/usr/bin/env python3
"""
Exploratory / post-submission: 14 measured markers (proposed primary) versus 17 markers
(sensitivity) on the same corrected NHANES reference and the same participant-phase profiles.

Panels
- 14: the directly measured analytes.
- 17 (E2): the 14 plus GLOBULIN, A/G ratio and BUN/creatinine ratio, each re-derived from
  the phase-mean components (TP - ALB, ALB/GLOB, BUN/CR) in both NHANES and the cohorts.
  Its reference covariance is exactly rank 15/17, so it is inverted with the
  Moore-Penrose pseudo-inverse; it is reported for sensitivity only.
Each panel is compared with its own empirical NHANES P95.

The profile file may hold more than one route for building the Bed Rest phase profiles
(column Profile_Route); each route is scored separately so that a difference caused by
the source policy is not mistaken for a panel effect.

Usage:
    python scripts/cross_dataset/run_panel_14_vs_17_comparison.py \
        --reference output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz \
        --profiles output/exploratory/panel_14_vs_17/phase_profiles_two_bedrest_routes.csv \
        --out output/exploratory/panel_14_vs_17
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "NHANES"))
from reference_population import ReferenceCriteria, fit_reference, select_reference  # noqa: E402

REPO_CYCLES = ("1999-2000", "2001-2002", "2003-2004", "2005-2006", "2009-2010", "2011-2012",
               "2013-2014", "2015-2016", "2017-March 2020")
REFERENCES = [
    ReferenceCriteria(cycles=REPO_CYCLES, label="corrected loader, repository cycles, all ages"),
    ReferenceCriteria(age_min=18, age_max=64, pregnancy="exclude", label="adults 18-64, non-pregnant, all cycles"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", type=Path, required=True)
    ap.add_argument("--profiles", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    table = pd.read_csv(a.reference, low_memory=False)
    profiles = pd.read_csv(a.profiles)
    if "Profile_Route" not in profiles:
        profiles["Profile_Route"] = "as provided"
    ids = ["Profile_Route", "Dataset", "Subject_ID", "Analysis_Phase"]

    rows, scores = [], []
    for crit in REFERENCES:
        subset, _ = select_reference(table, crit)
        for panel in ("14", "17"):
            model = fit_reference(subset, crit, panel)
            sc = model.score(profiles, ids)
            sc.insert(0, "reference", crit.describe())
            sc.insert(1, "panel", panel)
            scores.append(sc)
            for route, part in sc.groupby("Profile_Route"):
                top = part.loc[part["D"].idxmax()]
                rows.append({
                    "reference": crit.describe(), "panel": f"{panel} markers", "N": model.n,
                    "rank": f"{model.rank}/{len(model.panel)}",
                    "condition_number": model.condition_number, "P95": model.percentiles["P95"],
                    "profile_route": route, "above_P95": f"{int(part['above_P95'].sum())}/{len(part)}",
                    "largest": f"{top['Subject_ID']} {top['Analysis_Phase']} D={top['D']:.3f} "
                               f"(pct {top['empirical_percentile']:.1f})",
                })
    summary = pd.DataFrame(rows)
    summary.to_csv(a.out / "panel_comparison_summary.csv", index=False)
    allsc = pd.concat(scores)
    allsc.to_csv(a.out / "panel_comparison_profile_scores.csv", index=False)
    pd.set_option("display.width", 250)
    print(summary.to_string(index=False))
    wide = allsc.pivot_table(index=["reference", "Profile_Route", "Subject_ID", "Analysis_Phase"],
                             columns="panel", values="empirical_percentile")
    print(wide.round(1).to_string())


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
