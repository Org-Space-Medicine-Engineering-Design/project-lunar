#!/usr/bin/env python3
"""Reconcile the NHANES reference extraction workflows used across LUNAR (Dec 2026).

Workflows compared (each run with its own committed code, not a re-implementation):
  W1  main @ fb54a6b      scripts/cross_dataset/lunar_full_reference_mahalanobis.py::load_nhanes
  W2  PR #2 @ 23bb72a     same loader after nhanes_reference_rows.select_reference_rows
  W3  PR #9 @ 6e503f8     run_bsa_reference_sensitivity.py::load_nhanes + complete_panel,
                          duplicate-adjusted (drop 2017-2018), its own primary reference
  W4  OMROS 11 Nov 2026   lunar_ext.nhanes.build_clean_reference (+ BIOPRO_E, BIOPRO_L)
  W0  independent rebuild from the CDC BIOPRO .xpt files (the repo's Git-LFS objects)

Outputs (in --out):
  source_file_audit.csv          combined CSV vs raw .xpt, per source file (rows, SEQNs, values)
  workflow_counts_by_cycle.csv   complete-case N per workflow, cycle and panel
  pairwise_seqn_differences.csv  every SEQN difference between workflows, with its cause
  pairwise_value_differences.csv value disagreements on SEQNs both workflows keep
  reconciliation_summary.md      the comparison table and the explanation of each gap

The workflow sources go in --wf-dir, extracted unchanged from this repository:
  git show fb54a6b:scripts/cross_dataset/lunar_full_reference_mahalanobis.py > WF/w_main.py
  git show 23bb72a:scripts/cross_dataset/lunar_full_reference_mahalanobis.py > WF/w_pr2_main.py
  git show 23bb72a:scripts/NHANES/nhanes_reference_rows.py > WF/nhanes_reference_rows.py
  git show 6e503f8:scripts/cross_dataset/run_bsa_reference_sensitivity.py > WF/w_pr9.py
  (optional) WF/lunar_ext/ from the OMROS LAB 11 Nov 2026 package

Usage:
  python3 -I reconcile_nhanes_extraction.py --combined <nhanes_biopro_all_cycles_combined.csv> \
      --xpt-dir <dir with BIOPRO .xpt> --wf-dir <dir with workflow code> --out <dir>
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

DIRECT14 = ["ALBUMIN", "ALKALINE PHOSPHATASE", "ALT", "AST", "BILIRUBIN; TOTAL", "CALCIUM",
            "CARBON DIOXIDE", "CHLORIDE", "CREATININE", "GLUCOSE", "POTASSIUM", "PROTEIN; TOTAL",
            "SODIUM", "BUN"]
DERIVED3 = ["GLOBULIN", "ALBUMIN/GLOBULIN RATIO", "BUN/CREATININE RATIO"]
V17 = DIRECT14 + DERIVED3
COLS = {"ALBUMIN": "LBXSAL", "ALKALINE PHOSPHATASE": "LBXSAPSI", "ALT": "LBXSATSI",
        "AST": "LBXSASSI", "BILIRUBIN; TOTAL": "LBXSTB", "CALCIUM": "LBXSCA",
        "CARBON DIOXIDE": "LBXSC3SI", "CHLORIDE": "LBXSCLSI", "CREATININE": "LBXSCR",
        "GLUCOSE": "LBXSGL", "POTASSIUM": "LBXSKSI", "PROTEIN; TOTAL": "LBXSTP",
        "SODIUM": "LBXSNASI", "BUN": "LBXSBU", "GLOBULIN": "LBXSGB"}
ALT_2001 = {"LBXSAPSI": "LBDSAPSI", "LBXSTB": "LBDSTB", "LBXSCR": "LBDSCR"}
XPT_CYCLES = {"LAB18.xpt": "1999-2000", "L40_B.xpt": "2001-2002", "L40_C.xpt": "2003-2004",
              "BIOPRO_D.xpt": "2005-2006", "BIOPRO_E.xpt": "2007-2008", "BIOPRO_F.xpt": "2009-2010",
              "BIOPRO_G.xpt": "2011-2012", "BIOPRO_H.xpt": "2013-2014", "BIOPRO_I.xpt": "2015-2016",
              "BIOPRO_J.xpt": "2017-2018", "P_BIOPRO.xpt": "2017-March 2020",
              "BIOPRO_L.xpt": "2021-2023"}


def load_module(name: str, path: Path, extra_path: Path | None = None):
    if extra_path is not None and str(extra_path) not in sys.path:
        sys.path.insert(0, str(extra_path))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_xpt(path: Path) -> pd.DataFrame:
    return pd.read_sas(path, format="xport", encoding="latin1")


# ---------------------------------------------------------------- W0: raw rebuild
def raw_rebuild(xpt_dir: Path) -> pd.DataFrame:
    """First-exam BIOPRO rows of every cycle, read straight from the CDC .xpt files."""
    frames = []
    for f, cycle in XPT_CYCLES.items():
        p = xpt_dir / f
        if not p.exists():
            continue
        d = read_xpt(p)
        o = pd.DataFrame({"SEQN": d["SEQN"].astype("int64"), "nhanes_cycle": cycle, "source_file": f})
        for v, c in COLS.items():
            col = c if c in d else ALT_2001.get(c)
            o[v] = pd.to_numeric(d[col], errors="coerce") if col in d else np.nan
            # SAS XPORT stores an exact zero as ~5.4e-79 when read by pandas; restore it to 0
            o.loc[o[v].abs() < 1e-30, v] = 0.0
        frames.append(o)
    out = pd.concat(frames, ignore_index=True)
    out["GLOBULIN_REPORTED"] = out["GLOBULIN"]
    return out


def complete(df: pd.DataFrame, panel: list[str], rederive: bool) -> pd.DataFrame:
    d = df.copy()
    if rederive:
        d["GLOBULIN"] = d["PROTEIN; TOTAL"] - d["ALBUMIN"]
    d["ALBUMIN/GLOBULIN RATIO"] = d["ALBUMIN"] / d["GLOBULIN"].replace(0, np.nan)
    d["BUN/CREATININE RATIO"] = d["BUN"] / d["CREATININE"].replace(0, np.nan)
    vals = d[panel].apply(pd.to_numeric, errors="coerce")
    ok = vals.notna().all(axis=1) & (vals > 0).all(axis=1)
    return d.loc[ok]


# ---------------------------------------------------------------- source-file audit
def source_audit(combined: pd.DataFrame, raw_all: pd.DataFrame, xpt_dir: Path) -> pd.DataFrame:
    rows = []
    main = combined[combined["exam_type"].ne("second_exam")]
    for f, cycle in XPT_CYCLES.items():
        c = main[main["source_file"].eq(f)]
        r = raw_all[raw_all["source_file"].eq(f)]
        row = {"source_file": f, "cycle": cycle, "rows_raw_xpt": len(r), "rows_combined_csv": len(c)}
        if len(c) and len(r):
            m = c.merge(r, on="SEQN", suffixes=("_csv", "_xpt"))
            row["seqn_in_both"] = len(m)
            row["seqn_only_csv"] = len(set(c.SEQN) - set(r.SEQN))
            row["seqn_only_xpt"] = len(set(r.SEQN) - set(c.SEQN))
            worst = 0.0
            nmis = 0
            for v, col in COLS.items():
                csv_col = col if (col in m and m[col].notna().any()) else ALT_2001.get(col, col)
                if csv_col not in m:
                    continue
                a = pd.to_numeric(m[csv_col], errors="coerce").to_numpy()
                b = m[v].to_numpy()
                both = ~np.isnan(a) & ~np.isnan(b)
                diff = np.abs(a[both] - b[both])
                worst = max(worst, float(diff.max()) if diff.size else 0.0)
                nmis += int((np.isnan(a) != np.isnan(b)).sum())
            row["max_abs_value_diff"] = worst
            row["missingness_mismatches"] = nmis
        rows.append(row)
    sec = combined[combined["exam_type"].eq("second_exam")]
    if (xpt_dir / "L40_2_B.xpt").exists():
        r2 = read_xpt(xpt_dir / "L40_2_B.xpt")
        rows.append({"source_file": "L40_2_B.xpt", "cycle": "2001-2002 second exam",
                     "rows_raw_xpt": len(r2), "rows_combined_csv": len(sec),
                     "seqn_in_both": len(set(sec.SEQN) & set(r2.SEQN.astype("int64")))})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- workflows
def run_workflows(combined_csv: Path, xpt_dir: Path, wf: Path) -> dict[str, pd.DataFrame]:
    combined = pd.read_csv(combined_csv, low_memory=False)
    cyc = combined[combined["exam_type"].ne("second_exam")].drop_duplicates("SEQN").set_index("SEQN")
    out: dict[str, pd.DataFrame] = {}

    def tag(df):
        df = df.copy()
        df["SEQN"] = df["SEQN"].astype("int64")
        df["nhanes_cycle"] = df["SEQN"].map(cyc["nhanes_cycle"]).fillna(df.get("nhanes_cycle"))
        df["source_file"] = df["SEQN"].map(cyc["source_file"])
        return df

    w_main = load_module("w_main", wf / "w_main.py")
    out["W1_main_fb54a6b_17"] = tag(w_main.load_nhanes(combined_csv))

    w_pr2 = load_module("w_pr2", wf / "w_pr2_main.py", extra_path=wf)
    out["W2_PR2_17"] = tag(w_pr2.load_nhanes(combined_csv))

    w_pr9 = load_module("w_pr9", wf / "w_pr9.py")
    w_pr9.ROOT = combined_csv.parents[2]
    nh = w_pr9.load_nhanes(combined_csv)
    nh = nh.loc[nh["NHANES_Cycle"].astype(str).ne("2017-2018")]
    for name, panel in [("W3_PR9_14", w_pr9.PANEL_14), ("W3_PR9_17", w_pr9.PANEL_14 + DERIVED3)]:
        _, frame, _ = w_pr9.complete_panel(nh, list(panel))
        out[name] = tag(frame.rename(columns={"NHANES_Cycle": "nhanes_cycle"}))

    sys.path.insert(0, str(wf))
    try:  # optional: OMROS LAB 11 Nov 2026 package (lunar_ext/), sent to the LUNAR lead
        from lunar_ext.nhanes import build_clean_reference  # noqa: E402
        out["W4_OMROS_Nov11_17"] = tag(build_clean_reference(combined_csv, xpt_dir))
    except ImportError:
        print("lunar_ext not found in --wf-dir: skipping W4")

    raw_all = raw_rebuild(xpt_dir)
    raw = raw_all[raw_all["nhanes_cycle"].ne("2017-2018")]
    out["W0_raw_xpt_14"] = complete(raw, DIRECT14, rederive=True)
    out["W0_raw_xpt_17_reported_globulin"] = complete(raw, V17, rederive=False)
    out["W0_raw_xpt_17_rederived"] = complete(raw, V17, rederive=True)
    in_repo = raw["nhanes_cycle"].isin(set(combined["nhanes_cycle"]))
    out["W0_raw_xpt_14_repo_cycles"] = complete(raw[in_repo], DIRECT14, rederive=True)
    out["W0_raw_xpt_17_repo_cycles_reported_globulin"] = complete(raw[in_repo], V17, rederive=False)
    out["W0_raw_xpt_17_repo_cycles_rederived"] = complete(raw[in_repo], V17, rederive=True)
    out["_raw_all"] = raw_all
    out["_combined"] = combined
    return out


def explain(seqn: int, a: str, b: str, raw_all: pd.DataFrame) -> str:
    r = raw_all[raw_all["SEQN"].eq(seqn)]
    if r.empty:
        return "SEQN not in any BIOPRO file"
    src = ",".join(sorted(set(r["source_file"])))
    row = r.iloc[0]
    cyc = row["nhanes_cycle"]
    if cyc == "2017-2018":
        return "BIOPRO_J (2017-2018) participant: re-issued under a new SEQN in P_BIOPRO"
    if cyc in ("2007-2008", "2021-2023"):
        return f"{cyc} cycle ({src}) not in the repo combined CSV"
    miss = [v for v in DIRECT14 if pd.isna(row[v])]
    nonpos = [v for v in DIRECT14 if pd.notna(row[v]) and row[v] <= 0]
    tp_alb = row["PROTEIN; TOTAL"] - row["ALBUMIN"]
    glob_rep = row["GLOBULIN_REPORTED"]
    if cyc == "2001-2002" and not miss:
        return "2001-2002 participant: ALP/bilirubin/creatinine stored as LBDS* (dropped by LBXS*-only reader)"
    if pd.isna(glob_rep) and not miss:
        return "reported globulin (LBXSGB) missing; re-derived TP-ALB present"
    if pd.notna(glob_rep) and pd.notna(tp_alb) and abs(glob_rep - tp_alb) > 0.051:
        return f"reported globulin {glob_rep:g} vs TP-ALB {tp_alb:.2f}"
    if nonpos:
        return f"non-positive value: {nonpos}"
    if miss:
        return f"missing {miss}"
    if pd.notna(tp_alb) and tp_alb <= 0:
        return f"TP-ALB = {tp_alb:.2f} <= 0 (ratio undefined)"
    return f"{src}: no single-field cause found"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--combined", type=Path, required=True)
    ap.add_argument("--xpt-dir", type=Path, required=True)
    ap.add_argument("--wf-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    res = run_workflows(a.combined, a.xpt_dir, a.wf_dir)
    raw_all, combined = res.pop("_raw_all"), res.pop("_combined")

    audit = source_audit(combined, raw_all, a.xpt_dir)
    audit.to_csv(a.out / "source_file_audit.csv", index=False)

    cycles = list(XPT_CYCLES.values())
    tab = pd.DataFrame({k: v["nhanes_cycle"].value_counts() for k, v in res.items()}).reindex(cycles).fillna(0).astype(int)
    tab.loc["TOTAL"] = tab.sum()
    tab.to_csv(a.out / "workflow_counts_by_cycle.csv")

    pairs = [("W1_main_fb54a6b_17", "W2_PR2_17"), ("W2_PR2_17", "W3_PR9_17"),
             ("W3_PR9_17", "W3_PR9_14"), ("W3_PR9_14", "W0_raw_xpt_14_repo_cycles"),
             ("W3_PR9_17", "W0_raw_xpt_17_repo_cycles_rederived"),
             ("W2_PR2_17", "W0_raw_xpt_17_repo_cycles_reported_globulin"),
             ("W3_PR9_17", "W4_OMROS_Nov11_17"), ("W4_OMROS_Nov11_17", "W0_raw_xpt_17_rederived"),
             ("W0_raw_xpt_17_rederived", "W0_raw_xpt_14")]
    pairs = [(x, y) for x, y in pairs if x in res and y in res]
    drows, vrows, summ = [], [], []
    for x, y in pairs:
        sx, sy = set(res[x]["SEQN"]), set(res[y]["SEQN"])
        causes = {}
        for side, s in (("only_" + x, sx - sy), ("only_" + y, sy - sx)):
            for q in sorted(s):
                c = explain(q, x, y, raw_all)
                drows.append({"pair": f"{x} vs {y}", "side": side, "SEQN": q, "cause": c})
                causes[(side, c)] = causes.get((side, c), 0) + 1
        # value agreement on shared SEQNs (14 direct markers)
        m = res[x].drop_duplicates("SEQN").merge(res[y].drop_duplicates("SEQN"), on="SEQN", suffixes=("_x", "_y"))
        worst = {}
        for v in DIRECT14:
            if f"{v}_x" in m and f"{v}_y" in m:
                d = (pd.to_numeric(m[f"{v}_x"], errors="coerce") - pd.to_numeric(m[f"{v}_y"], errors="coerce")).abs()
                worst[v] = float(d.max()) if len(d) else 0.0
                n_diff = int((d > 1e-9).sum())
                if n_diff:
                    vrows.append({"pair": f"{x} vs {y}", "marker": v, "n_rows_differ": n_diff, "max_abs_diff": worst[v]})
        summ.append({"pair": f"{x} vs {y}", "N_x": len(sx), "N_y": len(sy), "both": len(sx & sy),
                     "only_x": len(sx - sy), "only_y": len(sy - sx), "net": len(sy) - len(sx),
                     "max_abs_value_diff_14": max(worst.values()) if worst else np.nan,
                     "causes": "; ".join(f"{k[0]}: {k[1]} ({n})" for k, n in sorted(causes.items(), key=lambda t: -t[1]))})
    pd.DataFrame(drows).to_csv(a.out / "pairwise_seqn_differences.csv", index=False)
    pd.DataFrame(vrows).to_csv(a.out / "pairwise_value_differences.csv", index=False)
    summ = pd.DataFrame(summ)
    summ.to_csv(a.out / "pairwise_summary.csv", index=False)

    with open(a.out / "reconciliation_summary.md", "w") as fh:
        fh.write("# NHANES extraction reconciliation\n\n## Complete-case N by workflow and cycle\n\n")
        fh.write(tab.to_markdown() + "\n\n## Pairwise SEQN reconciliation\n\n")
        fh.write(summ.to_markdown(index=False) + "\n\n## Combined CSV vs CDC .xpt (per source file)\n\n")
        fh.write(audit.to_markdown(index=False) + "\n")
    json.dump({k: int(len(v)) for k, v in res.items()}, open(a.out / "workflow_totals.json", "w"), indent=1)
    print(tab.to_string())
    print(summ.drop(columns="causes").to_string(index=False))
    for _, r in summ.iterrows():
        print(r["pair"], "->", r["causes"])
    print(audit.to_string(index=False))


if __name__ == "__main__":
    main()
