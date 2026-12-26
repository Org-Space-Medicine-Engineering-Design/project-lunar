"""Tests for the 1999-2000 kidney mapping (KIQ020) and the healthy vs disease reference check.

Run: python -m unittest discover -s tests -v
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "NHANES"))
sys.path.insert(0, str(ROOT / "scripts" / "cross_dataset"))

import nhanes_reference_builder as builder  # noqa: E402
import run_healthy_vs_disease_reference as hvd  # noqa: E402
from test_reference_population import synthetic_reference  # noqa: E402


class KidneyMappingTests(unittest.TestCase):
    def _load(self, files):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for name in files:
                (d / name).write_bytes(b"")
            with mock.patch.object(builder, "read_xpt", side_effect=lambda p: files[Path(p).name].copy()):
                return builder.load_conditions(d, pd.Series([1, 2, 3, 4, 11, 12])).set_index("SEQN")

    def test_1999_2000_kidney_read_from_kiq020(self):
        kiq = pd.DataFrame({"SEQN": [1.0, 2.0, 3.0, 4.0], "KIQ020": [1.0, 2.0, 9.0, np.nan]})
        out = self._load({"KIQ.xpt": kiq})
        self.assertEqual(out.loc[1, "kidney_disease"], "yes")
        self.assertEqual(out.loc[2, "kidney_disease"], "no")
        self.assertEqual(out.loc[3, "kidney_disease"], "unknown")   # don't know
        self.assertEqual(out.loc[4, "kidney_disease"], "unknown")   # missing
        self.assertEqual(out.loc[11, "kidney_disease"], "unknown")  # not in the file

    def test_kiq022_is_preferred_when_both_files_exist(self):
        files = {"KIQ_U_B.xpt": pd.DataFrame({"SEQN": [11.0, 12.0], "KIQ022": [2.0, 1.0]}),
                 "KIQ_B.xpt": pd.DataFrame({"SEQN": [11.0, 12.0], "KIQ020": [1.0, 2.0]})}
        out = self._load(files)
        self.assertEqual(out.loc[11, "kidney_disease"], "no")
        self.assertEqual(out.loc[12, "kidney_disease"], "yes")

    def test_without_kiq_file_1999_2000_stays_unknown(self):
        out = self._load({"DIQ.xpt": pd.DataFrame({"SEQN": [1.0], "DIQ010": [2.0]})})
        self.assertTrue(out["kidney_disease"].eq("unknown").all())


class HealthyVsDiseaseTests(unittest.TestCase):
    def setUp(self):
        t = synthetic_reference()
        t["nhanes_cycle"] = np.where(t.index % 5 == 0, "1999-2000", "2015-2016")
        for c in hvd.HEALTHY_CONDITIONS:
            t[c] = np.where(t["SEQN"] % 7 == 0, "yes", "no")
        t.loc[t["nhanes_cycle"].eq("1999-2000"), "kidney_disease"] = "unknown"
        self.before = t
        self.after = t.copy()
        mapped = self.after["nhanes_cycle"].eq("1999-2000")
        self.after.loc[mapped, "kidney_disease"] = np.where(self.after.loc[mapped, "SEQN"] % 7 == 0, "yes", "no")

    def test_before_kiq020_resets_only_1999_2000(self):
        back = hvd.before_kiq020(self.after)
        pd.testing.assert_series_equal(back["kidney_disease"], self.before["kidney_disease"])
        self.assertTrue(back.drop(columns="kidney_disease").equals(self.after.drop(columns="kidney_disease")))

    def test_mapping_adds_1999_2000_to_healthy_references(self):
        from reference_population import select_reference
        for key, crit in hvd.HEALTHY:
            if key not in hvd.KIQ020_SENSITIVE:
                continue
            b, _ = select_reference(self.before, crit)
            a, _ = select_reference(self.after, crit)
            self.assertEqual(int(b["nhanes_cycle"].eq("1999-2000").sum()), 0)
            self.assertGreater(int(a["nhanes_cycle"].eq("1999-2000").sum()), 0)
            self.assertGreater(len(a), len(b))

    def test_disease_members_report_the_condition(self):
        m = hvd.disease_members(self.after, "diabetes")
        self.assertTrue(m["diabetes"].eq("yes").all())
        self.assertTrue((m["AGE"] >= 25).all())
        self.assertFalse(m["PREGNANT"].any())

    def test_scoring_reports_every_route(self):
        from reference_population import DIRECT_14
        profiles = self.after.head(6)[DIRECT_14].reset_index(drop=True)
        profiles.insert(0, "Profile_Route", ["Flight Chemistry only, Ca total mg/dL (PR #9)"] * 3
                        + ["Inspiration4 CMP phase means (PR #9)"] * 3)
        profiles.insert(1, "Dataset", ["Bed Rest"] * 3 + ["Inspiration4"] * 3)
        profiles.insert(2, "Subject_ID", ["C1G0002", "C1G0003", "C1G0001"] * 2)
        profiles.insert(3, "Analysis_Phase", ["Pre-BR", "Pre-BR", "In-BR"] * 2)
        summaries, scores = hvd.score_all(self.after, profiles, "after KIQ020")
        self.assertEqual([s["reference_id"] for s in summaries], ["R2", "R7", "S1", "S2", "D1", "D2", "D3", "D4"])
        self.assertEqual(sum(len(s) for s in scores), 8 * len(profiles))
        before, _ = hvd.score_all(self.before, profiles, "before KIQ020")
        self.assertEqual([s["reference_id"] for s in before], ["R7", "S1", "S2"])


if __name__ == "__main__":
    unittest.main()
