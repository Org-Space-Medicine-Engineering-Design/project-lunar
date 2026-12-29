#!/usr/bin/env python3
"""
Exploratory / post-submission: how the choice of NHANES reference population changes
the LUNAR Mahalanobis results.

For each reference definition below, the 14- and 17-marker references are refitted
(means, SDs, covariance, inverse, empirical percentiles) with
scripts/NHANES/reference_population.py, and the participant-phase profiles are scored
against each one. Nothing here is a subgroup decision; the definitions are the ones
proposed in the M&M subgroup (Minh Tran, Steve Blattnig, Hayley Brawley) so they can
be compared on the same inputs.

Usage:
    python scripts/cross_dataset/run_reference_population_scenarios.py \
        --reference output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz \
        --profiles output/exploratory/bsa_sensitivity/sample_phase_profiles.csv \
        --out output/exploratory/reference_population
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "NHANES"))
from reference_population import ReferenceCriteria, fit_reference, select_reference  # noqa: E402

REPO_CYCLES = ("1999-2000", "2001-2002", "2003-2004", "2005-2006", "2009-2010", "2011-2012",
               "2013-2014", "2015-2016", "2017-March 2020")

# Smoking is not part of this definition. "unknown" is dropped, which removes 1999-2000
# (its kidney question is worded differently and is not mapped).
HEALTHY_CONDITIONS = ("diabetes", "hypertension", "heart_failure", "coronary_heart_disease", "angina",
                      "heart_attack", "stroke", "cancer", "liver_condition", "kidney_disease")

SCENARIOS = [
    ReferenceCriteria(cycles=REPO_CYCLES, label="R0 corrected loader, repository cycles, all ages (PR #9 primary)"),
    ReferenceCriteria(label="R1 all cycles incl. 2007-2008 and 2021-2023, all ages"),
    ReferenceCriteria(age_min=18, age_max=64, pregnancy="exclude", label="R2 adults 18-64, non-pregnant"),
    ReferenceCriteria(age_min=25, pregnancy="exclude", label="R3 age 25+, non-pregnant"),
    ReferenceCriteria(age_min=25, age_max=55, pregnancy="exclude", label="R4 age 25-55, non-pregnant"),
    ReferenceCriteria(age_min=18, age_max=64, sex="male", label="R5 men 18-64"),
    ReferenceCriteria(age_min=18, age_max=64, sex="female", pregnancy="exclude", label="R6 women 18-64, non-pregnant"),
    ReferenceCriteria(age_min=20, pregnancy="exclude", exclude_conditions=HEALTHY_CONDITIONS, unknown_conditions="drop",
                      label="R7 adults 20+, non-pregnant, no reported condition"),
]
ID_COLUMNS = ["Dataset", "Subject_ID", "Analysis_Phase"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", type=Path, required=True)
    ap.add_argument("--profiles", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--heldout-splits", type=int, default=5)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    table = pd.read_csv(a.reference, low_memory=False)
    profiles = pd.read_csv(a.profiles)

    summaries, scores, audits = [], [], []
    for crit in SCENARIOS:
        subset, audit = select_reference(table, crit)
        audit.insert(0, "reference", crit.describe())
        audits.append(audit)
        for panel, estimator in [("14", "empirical"), ("14", "ledoit_wolf"), ("17", "empirical")]:
            model = fit_reference(subset, crit, panel, estimator,
                                  heldout_splits=a.heldout_splits if (panel, estimator) == ("14", "empirical") else 0)
            summ = model.summary()
            if crit.sex == "both":
                sc = model.score(profiles, ID_COLUMNS)
                sc.insert(0, "reference", crit.describe())
                sc.insert(1, "panel", panel)
                sc.insert(2, "estimator", estimator)
                scores.append(sc)
                for ds in ("Bed Rest", "Inspiration4"):
                    part = sc[sc["Dataset"].eq(ds)]
                    summ[f"{ds} above P95"] = f"{int(part['above_P95'].sum())}/{len(part)}"
            summaries.append(summ)

    summary = pd.DataFrame(summaries)
    summary.to_csv(a.out / "reference_population_summary.csv", index=False)
    pd.concat(scores).to_csv(a.out / "profile_scores_by_reference.csv", index=False)
    pd.concat(audits).to_csv(a.out / "selection_audit_by_reference.csv", index=False)
    pd.set_option("display.width", 250)
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
