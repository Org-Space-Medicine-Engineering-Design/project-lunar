#!/usr/bin/env python3
"""
Build the corrected NHANES BIOPRO reference table, linked to demographics and
(optionally) self-reported health conditions, one row per participant.

Exploratory / post-submission. Descriptive reference only; not a clinical tool.

Rows (one per SEQN, first exam only):
- every BIOPRO cycle from 1999-2000 to 2021-2023 that is present in `--biopro-dir`;
- 2001-2002 alkaline phosphatase, total bilirubin and creatinine read from their
  2001-2002 names (LBDSAPSI, LBDSTB, LBDSCR);
- the 2001-2002 second exam (L40_2_B) is not part of the cross-sectional reference;
- 2017-2018 (BIOPRO_J) is dropped by default because the same participants are
  re-issued under new SEQNs in the 2017-March 2020 pre-pandemic file (P_BIOPRO).

Markers: the 14 directly measured analytes are kept as reported. GLOBULIN, the
A/G ratio and the BUN/creatinine ratio are re-derived from their components
(TP - ALB, ALB / GLOB, BUN / CR) and kept for the 17-marker sensitivity panel.
The NHANES-reported globulin is kept as GLOBULIN_REPORTED for audit.

Linkage (SEQN is unique within NHANES; P_DEMO re-issues 2017-2018 participants):
- DEMO files -> SEX, AGE (RIDAGEYR, top-coded by NHANES), PREGNANT (RIDEXPRG == 1),
  PREGNANCY_STATUS (yes / no / not_ascertained / not_asked), WTMEC2YR, SDMVPSU, SDMVSTRA;
  2017-March 2020 has no two-year weight, so its own weight is kept apart as WTMECPRP;
- questionnaire files, when present -> one column per condition in
  `HEALTH_CONDITIONS` coded yes / no / unknown. Missing files leave the
  condition as "unknown"; nothing is imputed.

Usage:
    python scripts/NHANES/nhanes_reference_builder.py \
        --biopro-dir data/raw/NHANES/biopro_xpt \
        --demo-dir data/raw/NHANES/demo_xpt \
        [--questionnaire-dir data/raw/NHANES/questionnaire_xpt] \
        [--demographics-csv path/to/linked_demographics.csv] \
        --out output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz

The .xpt files come from https://wwwn.cdc.gov/nchs/nhanes/ (public-use files).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

DIRECT_14 = [
    "ALBUMIN", "ALKALINE PHOSPHATASE", "ALT", "AST", "BILIRUBIN; TOTAL", "CALCIUM",
    "CARBON DIOXIDE", "CHLORIDE", "CREATININE", "GLUCOSE", "POTASSIUM", "PROTEIN; TOTAL",
    "SODIUM", "BUN",
]
DERIVED_3 = ["GLOBULIN", "ALBUMIN/GLOBULIN RATIO", "BUN/CREATININE RATIO"]
PANEL_17 = DIRECT_14 + DERIVED_3

BIOPRO_COLUMNS = {
    "ALBUMIN": "LBXSAL", "ALKALINE PHOSPHATASE": "LBXSAPSI", "ALT": "LBXSATSI",
    "AST": "LBXSASSI", "BILIRUBIN; TOTAL": "LBXSTB", "CALCIUM": "LBXSCA",
    "CARBON DIOXIDE": "LBXSC3SI", "CHLORIDE": "LBXSCLSI", "CREATININE": "LBXSCR",
    "GLUCOSE": "LBXSGL", "POTASSIUM": "LBXSKSI", "PROTEIN; TOTAL": "LBXSTP",
    "SODIUM": "LBXSNASI", "BUN": "LBXSBU",
}
NAMES_2001_2002 = {"LBXSAPSI": "LBDSAPSI", "LBXSTB": "LBDSTB", "LBXSCR": "LBDSCR"}

# file -> (cycle, DEMO file, questionnaire suffix)
CYCLES = {
    "LAB18.xpt": ("1999-2000", "DEMO.xpt", ""),
    "L40_B.xpt": ("2001-2002", "DEMO_B.xpt", "_B"),
    "L40_C.xpt": ("2003-2004", "DEMO_C.xpt", "_C"),
    "BIOPRO_D.xpt": ("2005-2006", "DEMO_D.xpt", "_D"),
    "BIOPRO_E.xpt": ("2007-2008", "DEMO_E.xpt", "_E"),
    "BIOPRO_F.xpt": ("2009-2010", "DEMO_F.xpt", "_F"),
    "BIOPRO_G.xpt": ("2011-2012", "DEMO_G.xpt", "_G"),
    "BIOPRO_H.xpt": ("2013-2014", "DEMO_H.xpt", "_H"),
    "BIOPRO_I.xpt": ("2015-2016", "DEMO_I.xpt", "_I"),
    "BIOPRO_J.xpt": ("2017-2018", "DEMO_J.xpt", "_J"),
    "P_BIOPRO.xpt": ("2017-March 2020", "P_DEMO.xpt", "P_"),
    "BIOPRO_L.xpt": ("2021-2023", "DEMO_L.xpt", "_L"),
}
DUPLICATED_CYCLE = "2017-2018"

# Self-reported conditions. Each entry: questionnaire file stem, candidate variable
# names (first one present is used), codes meaning "yes", codes meaning "no".
# 7 / 9 (refused / don't know) and missing stay "unknown".
HEALTH_CONDITIONS = {
    "diabetes": ("DIQ", ["DIQ010"], {1}, {2, 3}),          # 3 = borderline, kept as "no"
    "hypertension": ("BPQ", ["BPQ020"], {1}, {2}),
    "heart_failure": ("MCQ", ["MCQ160B", "MCQ160b"], {1}, {2}),
    "coronary_heart_disease": ("MCQ", ["MCQ160C", "MCQ160c"], {1}, {2}),
    "angina": ("MCQ", ["MCQ160D", "MCQ160d"], {1}, {2}),
    "heart_attack": ("MCQ", ["MCQ160E", "MCQ160e"], {1}, {2}),
    "stroke": ("MCQ", ["MCQ160F", "MCQ160f"], {1}, {2}),
    "cancer": ("MCQ", ["MCQ220"], {1}, {2}),
    "liver_condition": ("MCQ", ["MCQ160L", "MCQ160l"], {1}, {2}),
    "kidney_disease": ("KIQ_U", ["KIQ022"], {1}, {2}),
    "current_smoker": ("SMQ", ["SMQ040"], {1, 2}, {3}),     # asked if SMQ020 == 1
}
# 1999-2000 has no KIQ_U file. Its kidney questionnaire (KIQ.xpt) asks the same question
# ("ever told you had weak or failing kidneys", asked from age 20) as KIQ020, with the
# same codes (1 yes, 2 no, 7 refused, 9 don't know). Used only when the main file is absent.
CONDITION_ALTERNATES = {
    "kidney_disease": [("KIQ", ["KIQ020"])],
}
SAS_ZERO = 1e-30  # pandas reads an exact zero in SAS XPORT as ~5.4e-79


def read_xpt(path: Path) -> pd.DataFrame:
    return pd.read_sas(path, format="xport", encoding="latin1")


def load_biopro(biopro_dir: Path, drop_duplicated_cycle: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    frames, audit = [], []
    for fname, (cycle, _, _) in CYCLES.items():
        path = biopro_dir / fname
        if not path.exists():
            audit.append({"source_file": fname, "cycle": cycle, "rows": 0, "status": "file not found"})
            continue
        raw = read_xpt(path)
        out = pd.DataFrame({"SEQN": raw["SEQN"].astype("int64"), "nhanes_cycle": cycle, "source_file": fname})
        for marker, col in BIOPRO_COLUMNS.items():
            use = col if col in raw.columns else NAMES_2001_2002.get(col)
            vals = pd.to_numeric(raw[use], errors="coerce") if use in raw.columns else pd.Series(np.nan, index=raw.index)
            vals = vals.mask(vals.abs() < SAS_ZERO, 0.0)
            out[marker] = vals.to_numpy()
        gb = pd.to_numeric(raw["LBXSGB"], errors="coerce") if "LBXSGB" in raw.columns else np.nan
        out["GLOBULIN_REPORTED"] = gb
        status = "used"
        if drop_duplicated_cycle and cycle == DUPLICATED_CYCLE:
            status = "dropped: participants re-issued in P_BIOPRO (2017-March 2020)"
        audit.append({"source_file": fname, "cycle": cycle, "rows": len(out), "status": status})
        if status == "used":
            frames.append(out)
    bio = pd.concat(frames, ignore_index=True)
    dup = bio["SEQN"].duplicated(keep=False)
    if dup.any():
        raise ValueError(f"{int(dup.sum())} SEQN appear in more than one BIOPRO file")
    bio["GLOBULIN"] = bio["PROTEIN; TOTAL"] - bio["ALBUMIN"]
    bio["ALBUMIN/GLOBULIN RATIO"] = bio["ALBUMIN"] / bio["GLOBULIN"].where(bio["GLOBULIN"] > 0)
    bio["BUN/CREATININE RATIO"] = bio["BUN"] / bio["CREATININE"].where(bio["CREATININE"] > 0)
    return bio, pd.DataFrame(audit)


def pregnancy_status(df: pd.DataFrame) -> pd.Series:
    code = pd.to_numeric(df.get("RIDEXPRG"), errors="coerce")
    status = pd.Series("not_asked", index=df.index, dtype="object")
    status[code.eq(1)] = "yes"
    status[code.eq(2)] = "no"
    status[code.eq(3)] = "not_ascertained"
    return status


def load_demographics(demo_dir: Path | None, demographics_csv: Path | None) -> pd.DataFrame:
    keep = ["SEQN", "SEX", "AGE", "PREGNANT", "PREGNANCY_STATUS", "WTMEC2YR", "WTMECPRP", "SDMVPSU", "SDMVSTRA", "demo_file"]
    frames = []
    if demo_dir is not None:
        for _, (cycle, demo_file, _) in CYCLES.items():
            path = demo_dir / demo_file
            if not path.exists():
                continue
            d = read_xpt(path)
            o = pd.DataFrame({"SEQN": d["SEQN"].astype("int64")})
            o["SEX"] = pd.to_numeric(d["RIAGENDR"], errors="coerce").map({1.0: "male", 2.0: "female"})
            o["AGE"] = pd.to_numeric(d["RIDAGEYR"], errors="coerce")
            o["PREGNANCY_STATUS"] = pregnancy_status(d).to_numpy()
            o["PREGNANT"] = o["PREGNANCY_STATUS"].eq("yes")
            for c in ["WTMEC2YR", "WTMECPRP", "SDMVPSU", "SDMVSTRA"]:
                o[c] = pd.to_numeric(d[c], errors="coerce") if c in d.columns else np.nan
            o["demo_file"] = demo_file
            frames.append(o)
    if frames:
        demo = pd.concat(frames, ignore_index=True).drop_duplicates("SEQN", keep="first")
    else:
        demo = pd.DataFrame(columns=keep)
    if demographics_csv is not None:
        extra = pd.read_csv(demographics_csv)
        extra["SEQN"] = extra["SEQN"].astype("int64")
        extra["SEX"] = extra["SEX"].astype(str).str.lower()
        if "PREGNANCY_STATUS" not in extra:
            extra["PREGNANCY_STATUS"] = np.where(extra["PREGNANT"].astype(bool), "yes", "unknown")
        extra["demo_file"] = f"csv:{Path(demographics_csv).name}"
        extra = extra[[c for c in keep if c in extra.columns]]
        demo = pd.concat([demo, extra[~extra["SEQN"].isin(demo["SEQN"])]], ignore_index=True)
    return demo


def load_conditions(q_dir: Path | None, seqns: pd.Series) -> pd.DataFrame:
    out = pd.DataFrame({"SEQN": seqns.astype("int64").to_numpy()})
    for name in HEALTH_CONDITIONS:
        out[name] = "unknown"
    if q_dir is None:
        return out
    for name, (stem, candidates, yes, no) in HEALTH_CONDITIONS.items():
        vals = {}
        sources = [(stem, candidates)] + CONDITION_ALTERNATES.get(name, [])
        for _, (_, _, suffix) in CYCLES.items():
            for src_stem, src_candidates in sources:
                fname = f"P_{src_stem}.xpt" if suffix == "P_" else f"{src_stem}{suffix}.xpt"
                path = q_dir / fname
                if path.exists():
                    break
            else:
                continue
            d = read_xpt(path)
            col = next((c for c in src_candidates if c in d.columns), None)
            if col is None:
                continue
            code = pd.to_numeric(d[col], errors="coerce")
            lab = pd.Series("unknown", index=d.index, dtype="object")
            lab[code.isin(yes)] = "yes"
            lab[code.isin(no)] = "no"
            if name == "current_smoker" and "SMQ020" in d.columns:
                lab[pd.to_numeric(d["SMQ020"], errors="coerce").eq(2)] = "no"  # never smoked 100 cigarettes
            vals.update(dict(zip(d["SEQN"].astype("int64"), lab)))
        out[name] = out["SEQN"].map(vals).fillna("unknown")
    return out


def build_reference(biopro_dir: Path, demo_dir: Path | None = None, questionnaire_dir: Path | None = None,
                    demographics_csv: Path | None = None, drop_duplicated_cycle: bool = True,
                    require_complete: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    bio, audit = load_biopro(biopro_dir, drop_duplicated_cycle)
    require = require_complete if require_complete is not None else PANEL_17
    vals = bio[require]
    complete = vals.notna().all(axis=1) & (vals > 0).all(axis=1)
    audit = pd.concat([audit, pd.DataFrame([
        {"source_file": "all", "cycle": "all", "rows": int(len(bio)), "status": "first-exam rows used"},
        {"source_file": "all", "cycle": "all", "rows": int((~complete).sum()), "status": "dropped: incomplete or non-positive marker"},
    ])], ignore_index=True)
    ref = bio.loc[complete].reset_index(drop=True)
    demo = load_demographics(demo_dir, demographics_csv)
    ref = ref.merge(demo, on="SEQN", how="left", validate="one_to_one")
    cond = load_conditions(questionnaire_dir, ref["SEQN"])
    ref = ref.merge(cond, on="SEQN", how="left", validate="one_to_one")
    audit = pd.concat([audit, pd.DataFrame([
        {"source_file": "all", "cycle": "all", "rows": int(len(ref)), "status": "complete-case reference rows"},
        {"source_file": "all", "cycle": "all", "rows": int(ref["AGE"].notna().sum()), "status": "rows linked to demographics"},
    ] + [
        {"source_file": "questionnaire", "cycle": "all", "rows": int(ref[c].eq(v).sum()), "status": f"{c} == {v}"}
        for c in HEALTH_CONDITIONS for v in ("yes", "no")
    ])], ignore_index=True)
    return ref, audit


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--biopro-dir", type=Path, required=True)
    ap.add_argument("--demo-dir", type=Path)
    ap.add_argument("--questionnaire-dir", type=Path)
    ap.add_argument("--demographics-csv", type=Path,
                    help="Optional SEQN-level SEX/AGE/PREGNANT table for cycles whose DEMO file is absent")
    ap.add_argument("--keep-2017-2018", action="store_true", help="Do not drop BIOPRO_J (duplicates P_BIOPRO)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    ref, audit = build_reference(a.biopro_dir, a.demo_dir, a.questionnaire_dir, a.demographics_csv,
                                 drop_duplicated_cycle=not a.keep_2017_2018)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    ref.to_csv(a.out, index=False)
    audit.to_csv(a.out.with_name("nhanes_reference_build_audit.csv"), index=False)
    print(audit.to_string(index=False))
    print(ref["nhanes_cycle"].value_counts().sort_index().to_string())


if __name__ == "__main__":
    main()
