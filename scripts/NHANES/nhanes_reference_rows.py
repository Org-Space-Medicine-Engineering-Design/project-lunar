#!/usr/bin/env python3
"""
Row selection for the NHANES BIOPRO reference used by the LUNAR Mahalanobis scripts.

`nhanes_biopro_all_cycles_combined.csv` row-stacks the BIOPRO files of every cycle.
Read as-is, three things distort the reference population:

1. 2001-2002 (L40_B.xpt) stores alkaline phosphatase, total bilirubin and creatinine
   as LBDSAPSI, LBDSTB and LBDSCR (same units as LBXSAPSI, LBXSTB and LBXSCR in the
   other cycles). Reading only the LBXS* names leaves those three markers empty for
   the cycle, so almost all of its participants fail the complete-case filter.
2. The 2001-2002 second-exam file (L40_2_B.xpt) is a repeat draw on a subset of the
   same participants. Stacking it and keeping the first non-missing value per SEQN
   mixes first- and second-exam values within one person.
3. 2017-2018 (BIOPRO_J.xpt) participants are re-issued under new SEQNs in the
   2017-March 2020 pre-pandemic file (P_BIOPRO.xpt), so they enter the reference twice.
   In the committed CSV, all 5,881 complete-case J profiles (14 measured markers)
   reappear exactly in P_BIOPRO; the 2015-2016 cycle used as a control has 0 matches.

`select_reference_rows()` applies the three corrections and returns an audit table
of how many rows each step touched, so the change is visible in the run log.
It does not change units, markers, transformations or any other method.
"""

from __future__ import annotations

import pandas as pd

# 2001-2002 names for markers that other cycles store as LBXS*. Same units.
ALT_NAMES_2001_2002 = {
    "LBXSAPSI": "LBDSAPSI",  # alkaline phosphatase, U/L
    "LBXSTB": "LBDSTB",      # total bilirubin, mg/dL
    "LBXSCR": "LBDSCR",      # creatinine, mg/dL
}

SECOND_EXAM_TYPE = "second_exam"
DUPLICATED_CYCLE = "2017-2018"  # re-issued inside "2017-March 2020" (P_BIOPRO)


def select_reference_rows(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (rows to use as the NHANES reference, audit table)."""
    df = raw.copy()
    audit = []

    for primary, alt in ALT_NAMES_2001_2002.items():
        if alt not in df.columns:
            continue
        if primary not in df.columns:
            df[primary] = pd.NA
        prim = pd.to_numeric(df[primary], errors="coerce")
        alt_vals = pd.to_numeric(df[alt], errors="coerce")
        filled = prim.isna() & alt_vals.notna()
        df[primary] = prim.where(~filled, alt_vals)
        audit.append({"step": f"fill {primary} from {alt} (2001-2002 naming)", "rows": int(filled.sum())})

    if "exam_type" in df.columns:
        second = df["exam_type"].eq(SECOND_EXAM_TYPE)
        audit.append({"step": "drop 2001-2002 second-exam rows (repeat draw, same SEQN)", "rows": int(second.sum())})
        df = df[~second]

    if "nhanes_cycle" in df.columns:
        dup = df["nhanes_cycle"].astype(str).eq(DUPLICATED_CYCLE)
        audit.append({"step": "drop 2017-2018 rows (re-issued in 2017-March 2020 pre-pandemic file)", "rows": int(dup.sum())})
        df = df[~dup]

    audit.append({"step": "rows kept", "rows": int(len(df))})
    return df.reset_index(drop=True), pd.DataFrame(audit)
