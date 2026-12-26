#!/usr/bin/env python3
"""
Exploratory / post-submission: Bed Rest and Inspiration4 profiles scored on the 14-marker
panel against healthy NHANES references and against disease-specific references.

Question from Steve Blattnig (18 December 2026): compare the small-N profiles with an
astronaut-like healthy NHANES reference (age over 25, no major conditions) and, separately,
with NHANES participants who report specific diseases.

References (all on the corrected, linked NHANES table from nhanes_reference_builder.py):
- R2: adults 18-64, non-pregnant.
- R7: adults 20+, non-pregnant, none of the ten reported conditions, unknown dropped.
- S1: age 25+, non-pregnant, none of the ten reported conditions, unknown dropped
  (Steve's healthy reference).
- S2: age 25-55, non-pregnant, none of the ten reported conditions, unknown dropped.
- D1-D4: age 25+, non-pregnant, reporting diabetes, kidney disease, liver condition or
  heart failure (groups overlap).

R7, S1 and S2 are also evaluated with the 1999-2000 kidney status reset to "unknown",
which is the table before KIQ020 was mapped, so the effect of that mapping is visible.

Profiles: output/exploratory/panel_14_vs_17/phase_profiles_two_bedrest_routes.csv (PR #12),
with both Bed Rest routes (Flight Chemistry only, all panels pooled) and Inspiration4.

A distance or percentile describes how far a profile sits from the chosen reference. It is
not a diagnosis, a disease probability or a causal effect.

Usage:
    python scripts/cross_dataset/run_healthy_vs_disease_reference.py \
        --reference output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz \
        --profiles output/exploratory/panel_14_vs_17/phase_profiles_two_bedrest_routes.csv \
        --out output/exploratory/healthy_vs_disease_reference
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "NHANES"))
from reference_population import ReferenceCriteria, fit_reference, select_reference  # noqa: E402

HEALTHY_CONDITIONS = ("diabetes", "hypertension", "heart_failure", "coronary_heart_disease", "angina",
                      "heart_attack", "stroke", "cancer", "liver_condition", "kidney_disease")
DISEASES = {"diabetes": "D1", "kidney_disease": "D2", "liver_condition": "D3", "heart_failure": "D4"}
DISEASE_LABELS = {"diabetes": "diabetes", "kidney_disease": "kidney disease",
                  "liver_condition": "liver condition", "heart_failure": "heart failure"}
HEALTHY = [
    ("R2", ReferenceCriteria(age_min=18, age_max=64, pregnancy="exclude",
                             label="R2 adults 18-64, non-pregnant")),
    ("R7", ReferenceCriteria(age_min=20, pregnancy="exclude", exclude_conditions=HEALTHY_CONDITIONS,
                             unknown_conditions="drop", label="R7 adults 20+, non-pregnant, no reported condition")),
    ("S1", ReferenceCriteria(age_min=25, pregnancy="exclude", exclude_conditions=HEALTHY_CONDITIONS,
                             unknown_conditions="drop", label="S1 age 25+, non-pregnant, no reported condition")),
    ("S2", ReferenceCriteria(age_min=25, age_max=55, pregnancy="exclude", exclude_conditions=HEALTHY_CONDITIONS,
                             unknown_conditions="drop", label="S2 age 25-55, non-pregnant, no reported condition")),
]
KIQ020_SENSITIVE = {"R7", "S1", "S2"}
ID_COLUMNS = ["Profile_Route", "Dataset", "Subject_ID", "Analysis_Phase"]
ROUTE_SHORT = {
    "Flight Chemistry only, Ca total mg/dL (PR #9)": "Bed Rest, Flight Chemistry only",
    "overlap workbook v3, all panels pooled, Ca total mg/dL (OMROS Nov 11)": "Bed Rest, all panels pooled",
    "Inspiration4 CMP phase means (PR #9)": "Inspiration4",
}


def before_kiq020(table: pd.DataFrame) -> pd.DataFrame:
    """The linked table as built before 1999-2000 kidney disease was read from KIQ020."""
    out = table.copy()
    out.loc[out["nhanes_cycle"].eq("1999-2000"), "kidney_disease"] = "unknown"
    return out


def disease_members(table: pd.DataFrame, condition: str) -> pd.DataFrame:
    base, _ = select_reference(table, ReferenceCriteria(age_min=25, pregnancy="exclude"))
    return base[base[condition].eq("yes")].copy()


def score_all(table: pd.DataFrame, profiles: pd.DataFrame, version: str) -> tuple[list[dict], list[pd.DataFrame]]:
    summaries, scores = [], []
    jobs = []
    for key, crit in HEALTHY:
        if version == "before KIQ020" and key not in KIQ020_SENSITIVE:
            continue
        subset, _ = select_reference(table, crit)
        jobs.append((key, crit.describe(), "healthy reference", subset, crit))
    if version == "after KIQ020":
        for cond, key in DISEASES.items():
            members = disease_members(table, cond)
            label = f"{key} age 25+, non-pregnant, reports {DISEASE_LABELS[cond]}"
            jobs.append((key, label, "disease reference", members,
                         ReferenceCriteria(age_min=25, pregnancy="exclude", label=label)))
    for key, label, kind, subset, crit in jobs:
        model = fit_reference(subset, crit, "14")
        sc = model.score(profiles, ID_COLUMNS)
        sc.insert(0, "kidney_1999_2000", version)
        sc.insert(1, "reference_id", key)
        sc.insert(2, "reference", label)
        scores.append(sc)
        row = {"kidney_1999_2000": version, "reference_id": key, "reference": label, "reference_type": kind,
               "N": model.n, "N_1999_2000": int(subset["nhanes_cycle"].eq("1999-2000").sum()),
               "condition_number": round(model.condition_number, 2), "P95": round(model.percentiles["P95"], 3)}
        for route, short in ROUTE_SHORT.items():
            part = sc[sc["Profile_Route"].eq(route)]
            row[f"{short}: above P95"] = f"{int(part['above_P95'].sum())}/{len(part)}"
        for sid in ("C1G0002", "C1G0003"):
            for route, short in ROUTE_SHORT.items():
                if short == "Inspiration4":
                    continue
                hit = sc[sc["Profile_Route"].eq(route) & sc["Subject_ID"].eq(sid) & sc["Analysis_Phase"].eq("Pre-BR")]
                if len(hit):
                    row[f"{sid} Pre-BR pct, {short.replace('Bed Rest, ', '')}"] = round(float(hit["empirical_percentile"].iloc[0]), 1)
        summaries.append(row)
    return summaries, scores


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reference", type=Path, required=True)
    ap.add_argument("--profiles", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    table = pd.read_csv(a.reference, low_memory=False)
    profiles = pd.read_csv(a.profiles)
    if "Profile_Route" not in profiles:
        raise ValueError("profiles need a Profile_Route column (see PR #12)")

    summaries, scores = [], []
    for version, t in (("before KIQ020", before_kiq020(table)), ("after KIQ020", table)):
        s, c = score_all(t, profiles, version)
        summaries += s
        scores += c
    summary = pd.DataFrame(summaries)
    summary.to_csv(a.out / "healthy_vs_disease_summary.csv", index=False)
    pd.concat(scores).to_csv(a.out / "profile_scores_healthy_vs_disease.csv", index=False)

    rows = []
    for version, t in (("before KIQ020", before_kiq020(table)), ("after KIQ020", table)):
        k = t[t["nhanes_cycle"].eq("1999-2000")]
        counts = k["kidney_disease"].value_counts()
        row = {"kidney_1999_2000": version, "rows_1999_2000": len(k),
               "kidney_yes": int(counts.get("yes", 0)), "kidney_no": int(counts.get("no", 0)),
               "kidney_unknown": int(counts.get("unknown", 0))}
        for key, crit in HEALTHY:
            if key in KIQ020_SENSITIVE:
                subset, _ = select_reference(t, crit)
                row[f"{key}_N"] = len(subset)
                row[f"{key}_N_1999_2000"] = int(subset["nhanes_cycle"].eq("1999-2000").sum())
        rows.append(row)
    pd.DataFrame(rows).to_csv(a.out / "kiq020_mapping_before_after.csv", index=False)

    pd.set_option("display.width", 300)
    pd.set_option("display.max_columns", 30)
    print(pd.DataFrame(rows).to_string(index=False))
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
