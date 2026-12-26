#!/usr/bin/env python3
"""
Download the public NHANES DEMO and health-questionnaire .xpt files used by
nhanes_reference_builder.py (age, sex, pregnancy, survey design, and the
self-reported conditions in HEALTH_CONDITIONS).

Files come from the CDC NHANES public-use data site and are saved unchanged.
Run once on a machine with internet access, then commit the files with Git LFS
like the existing BIOPRO .xpt files.

    python scripts/NHANES/fetch_nhanes_linkage_files.py --out data/raw/NHANES

Writes demo_xpt/, questionnaire_xpt/ and a SHA-256 manifest of what was downloaded.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.error
import urllib.request
from pathlib import Path

URL = "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/{year}/DataFiles/{name}.xpt"
# cycle start year -> (DEMO name, questionnaire suffix)
CYCLES = {1999: ("DEMO", ""), 2001: ("DEMO_B", "_B"), 2003: ("DEMO_C", "_C"), 2005: ("DEMO_D", "_D"),
          2007: ("DEMO_E", "_E"), 2009: ("DEMO_F", "_F"), 2011: ("DEMO_G", "_G"), 2013: ("DEMO_H", "_H"),
          2015: ("DEMO_I", "_I"), 2017: ("DEMO_J", "_J"), 2021: ("DEMO_L", "_L")}
QUESTIONNAIRES = ["DIQ", "BPQ", "MCQ", "KIQ_U", "SMQ"]


def fetch(url: str, dest: Path) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()
    if data[:6] != b"HEADER":
        raise ValueError(f"{url} did not return an XPORT file")
    dest.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data/raw/NHANES"))
    a = ap.parse_args()
    jobs = []
    for year, (demo, suffix) in CYCLES.items():
        jobs.append((year, demo, a.out / "demo_xpt"))
        jobs += [(year, f"{q}{suffix}", a.out / "questionnaire_xpt") for q in QUESTIONNAIRES
                 if not (year == 1999 and q == "KIQ_U")]  # KIQ_U starts in 2001-2002; 1999-2000 uses KIQ.xpt
    jobs.append((2017, "P_DEMO", a.out / "demo_xpt"))
    jobs += [(2017, f"P_{q}", a.out / "questionnaire_xpt") for q in QUESTIONNAIRES]
    jobs.append((1999, "KIQ", a.out / "questionnaire_xpt"))  # 1999-2000 kidney questionnaire (KIQ020)
    manifest, failed = [], []
    for year, name, folder in jobs:
        url = URL.format(year=year, name=name)
        try:
            digest = fetch(url, folder / f"{name}.xpt")
            manifest.append(f"{digest}  {folder.name}/{name}.xpt  {url}")
            print("ok  ", name)
        except (urllib.error.URLError, ValueError) as exc:
            failed.append(f"{name}: {exc}")
            print("MISS", name, exc, file=sys.stderr)
    (a.out / "linkage_files_SHA256.txt").write_text("\n".join(manifest) + "\n")
    if failed:
        print(f"{len(failed)} files not downloaded; their conditions stay 'unknown'.", file=sys.stderr)


if __name__ == "__main__":
    main()
