#!/usr/bin/env python3
"""
Comparator for the NHANES reference loading fix (fix/nhanes-reference-loading).

Runs the whole-reference Mahalanobis computation from
scripts/cross_dataset/lunar_full_reference_mahalanobis.py on the committed inputs,
with the reference rows selected as at the submission tag ("tag") and as in this
branch ("pr"), and on two marker bases:

  17  - the submitted 17-marker panel, cohort values exactly as the script loads them
  17r - same panel, but GLOBULIN, A/G ratio and BUN/Cr ratio re-derived from the
        phase-mean components in both cohorts (as they already are in NHANES)
  14  - the 14 measured markers only (GLOBULIN, A/G ratio, BUN/Cr ratio removed)

Distance, ridge (1e-6) and inverse (pinvh) are the script's own. Nothing else changes:
bed-rest calcium is still loaded as in the submission (separate decision).

Run from the repository root:
    python scripts/validation/compare_nhanes_reference_loading.py \
        --inputs output/Workbooks --outdir output/validation/nhanes_reference_loading
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.linalg import pinvh

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ["GLOBULIN", "ALBUMIN/GLOBULIN RATIO", "BUN/CREATININE RATIO"]


def load_module():
    path = ROOT / "scripts" / "cross_dataset" / "lunar_full_reference_mahalanobis.py"
    spec = importlib.util.spec_from_file_location("lunar_full_ref", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rederive(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["GLOBULIN"] = out["PROTEIN; TOTAL"] - out["ALBUMIN"]
    out["ALBUMIN/GLOBULIN RATIO"] = out["ALBUMIN"] / out["GLOBULIN"]
    out["BUN/CREATININE RATIO"] = out["BUN"] / out["CREATININE"]
    return out


def distances(mod, nhanes, i4, br, markers):
    nh = nhanes[markers].copy()
    vals = {"Inspiration4": i4[markers].copy(), "Bed Rest": br[markers].copy()}
    for v in mod.SKEWED_VARS:
        if v in markers:
            nh[v] = np.log(nh[v])
            for d in vals.values():
                d[v] = np.log(d[v])
    mu, sd = nh.mean(), nh.std(ddof=1)
    nh_z = ((nh - mu) / sd).to_numpy(float)
    centroid = nh_z.mean(axis=0)
    cov = np.cov(nh_z, rowvar=False)
    eig = np.linalg.eigvalsh(cov)
    inv = pinvh(cov + np.eye(len(markers)) * 1e-6)
    rows = []
    for ds, meta in [("Inspiration4", i4), ("Bed Rest", br)]:
        z = ((vals[ds] - mu) / sd).to_numpy(float)
        for k in range(len(meta)):
            d = z[k] - centroid
            rows.append({"Dataset": ds, "Subject_ID": meta["Subject_ID"].iloc[k],
                         "Phase": meta["Analysis_Phase"].iloc[k], "D": float(np.sqrt(d @ inv @ d))})
    return pd.DataFrame(rows), eig, mu, sd


def plot_comparator(d: pd.DataFrame, out_png: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(1, 2, figsize=(11, 4.8))
    markers = {"Inspiration4": "o", "Bed Rest": "s"}
    for ds, g in d.groupby("Dataset"):
        ax[0].scatter(g["tag_17"], g["pr_17"], marker=markers[ds], label=ds, s=40)
        ax[1].scatter(g["tag_14"], g["pr_14"], marker=markers[ds], label=ds, s=40)
    lim0 = [2, 500]
    ax[0].set_xscale("log")
    ax[0].set_yscale("log")
    ax[0].plot(lim0, lim0, "k--", lw=0.8)
    ax[0].set_xlim(lim0)
    ax[0].set_ylim(lim0)
    ax[0].set_xlabel("Submission tag (17 markers)")
    ax[0].set_ylabel("With loading fix (17 markers)")
    ax[0].set_title("A. Submitted 17-marker panel\nfix makes BUN/Cr direction exactly singular (ridge 1e-6)", fontsize=10)
    gap14 = (d["pr_14"] - d["tag_14"]).abs().max()
    lim1 = [0, 18]
    ax[1].plot(lim1, lim1, "k--", lw=0.8)
    ax[1].set_xlim(lim1)
    ax[1].set_ylim(lim1)
    ax[1].set_xlabel("Submission tag (14 measured markers)")
    ax[1].set_ylabel("With loading fix (14 measured markers)")
    ax[1].set_title(f"B. 14 measured markers\nloading fix changes D by at most {gap14:.2f}", fontsize=10)
    for a in ax:
        a.legend(fontsize=8, loc="upper left")
        a.grid(alpha=0.3)
    fig.suptitle("NHANES reference loading fix: Mahalanobis distance per subject-phase (17 points)", fontsize=11)
    fig.tight_layout()
    fig.savefig(out_png, dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", default="output/Workbooks", type=Path)
    ap.add_argument("--outdir", default="output/validation/nhanes_reference_loading", type=Path)
    args = ap.parse_args()
    args.outdir.mkdir(parents=True, exist_ok=True)

    mod = load_module()
    nh_csv = args.inputs / "nhanes_biopro_all_cycles_combined.csv"
    with contextlib.redirect_stdout(io.StringIO()):
        i4 = mod.load_i4(args.inputs / "LUNAR_Inspiration4_OVERLAP_Summary_v1.xlsx")
        br = mod.load_bedrest(args.inputs / "LUNAR_BedRest_Campaign1_OVERLAP_Summary_v3.xlsx")
        ref = {"pr": mod.load_nhanes(nh_csv)}
        selector = mod.select_reference_rows
        mod.select_reference_rows = lambda raw: (raw, pd.DataFrame())  # submission-tag row selection
        ref["tag"] = mod.load_nhanes(nh_csv)
        mod.select_reference_rows = selector

    m17 = list(mod.TRUE_17_VARIABLES)
    m14 = [v for v in m17 if v not in DERIVED]
    variants = {
        "tag_17": ("tag", m17, False), "pr_17": ("pr", m17, False),
        "tag_17r": ("tag", m17, True), "pr_17r": ("pr", m17, True),
        "tag_14": ("tag", m14, False), "pr_14": ("pr", m14, False),
    }

    subj, phase, cond, ref_stats = [], [], [], []
    for name, (r, markers, rd) in variants.items():
        a, b = (rederive(i4), rederive(br)) if rd else (i4, br)
        d, eig, mu, sd = distances(mod, ref[r], a, b, markers)
        d["Variant"] = name
        subj.append(d)
        phase.append(d.groupby(["Dataset", "Phase"], as_index=False)["D"].median().assign(Variant=name))
        cond.append({"Variant": name, "Reference_N": len(ref[r]), "Markers": len(markers),
                     "Smallest_eigenvalue": eig[0], "Second_smallest": eig[1],
                     "Largest_eigenvalue": eig[-1]})
        if name in ("tag_17", "pr_17"):
            ref_stats.append(pd.DataFrame({"Variant": name, "Variable": markers,
                                           "Mean_after_transform": mu.values, "SD_after_transform": sd.values}))

    subj = pd.concat(subj).pivot_table(index=["Dataset", "Subject_ID", "Phase"], columns="Variant", values="D").reset_index()
    phase = pd.concat(phase).pivot_table(index=["Dataset", "Phase"], columns="Variant", values="D").reset_index()
    order = ["Dataset", "Subject_ID", "Phase", *variants]
    subj = subj[[c for c in order if c in subj.columns]]
    phase = phase[[c for c in ["Dataset", "Phase", *variants] if c in phase.columns]]
    cond = pd.DataFrame(cond)
    rs = pd.concat(ref_stats).pivot_table(index="Variable", columns="Variant",
                                          values=["Mean_after_transform", "SD_after_transform"])
    rs.columns = [f"{a}_{b}" for a, b in rs.columns]
    rs = rs.reset_index()

    raw = pd.read_csv(nh_csv, low_memory=False, usecols=["SEQN", "nhanes_cycle"])
    cyc = raw.groupby("SEQN")["nhanes_cycle"].first()
    by_cycle = pd.DataFrame({r: cyc.reindex(ref[r]["SEQN"]).value_counts() for r in ("tag", "pr")}).fillna(0).astype(int)
    by_cycle = by_cycle.rename_axis("nhanes_cycle").reset_index().sort_values("nhanes_cycle")

    ratio_gap = {}
    for r in ("tag", "pr"):
        nh = ref[r]
        gap = (np.log(nh["BUN/CREATININE RATIO"]) - (np.log(nh["BUN"]) - np.log(nh["CREATININE"]))).abs() > 1e-9
        ratio_gap[r] = int(gap.sum())

    with pd.ExcelWriter(args.outdir / "nhanes_reference_loading_comparator.xlsx", engine="openpyxl") as w:
        phase.to_excel(w, index=False, sheet_name="Phase_Medians")
        subj.to_excel(w, index=False, sheet_name="Subject_Distances")
        cond.to_excel(w, index=False, sheet_name="Covariance_Conditioning")
        by_cycle.to_excel(w, index=False, sheet_name="Reference_N_By_Cycle")
        rs.to_excel(w, index=False, sheet_name="Reference_Mean_SD_17")
        pd.DataFrame([{"Reference": k, "Participants_with_BUN_Cr_ratio_not_equal_BUN_over_Cr": v}
                      for k, v in ratio_gap.items()]).to_excel(w, index=False, sheet_name="Ratio_Consistency")
    phase.to_csv(args.outdir / "phase_medians.csv", index=False)
    subj.to_csv(args.outdir / "subject_distances.csv", index=False)
    cond.to_csv(args.outdir / "covariance_conditioning.csv", index=False)
    by_cycle.to_csv(args.outdir / "reference_n_by_cycle.csv", index=False)

    plot_comparator(subj, args.outdir / "Figure_V1_loading_fix_comparator.png")

    pd.set_option("display.width", 200)
    print("Reference N by cycle:\n", by_cycle.to_string(index=False))
    print("\nParticipants whose BUN/Cr ratio != BUN/Cr:", ratio_gap)
    print("\nCovariance conditioning:\n", cond.to_string(index=False))
    print("\nPhase medians:\n", phase.round(2).to_string(index=False))
    print("\nSubject distances:\n", subj.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
