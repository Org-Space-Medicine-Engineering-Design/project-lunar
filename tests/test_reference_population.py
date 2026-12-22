"""Tests for the dynamic NHANES reference population (exploratory / post-submission).

Run: python -m unittest discover -s tests -v
"""
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "NHANES"))

import nhanes_reference_builder as builder  # noqa: E402
from reference_population import (  # noqa: E402
    DIRECT_14, PANELS, ReferenceCriteria, fit_reference, select_reference, transform,
)


def synthetic_reference(n=4000, seed=0):
    rng = np.random.default_rng(seed)
    base = {
        "ALBUMIN": 4.3, "ALKALINE PHOSPHATASE": 70, "ALT": 22, "AST": 23, "BILIRUBIN; TOTAL": 0.7,
        "CALCIUM": 9.4, "CARBON DIOXIDE": 25, "CHLORIDE": 103, "CREATININE": 0.9, "GLUCOSE": 95,
        "POTASSIUM": 4.0, "PROTEIN; TOTAL": 7.1, "SODIUM": 139, "BUN": 13,
    }
    df = pd.DataFrame({k: v * np.exp(rng.normal(0, 0.08, n)) for k, v in base.items()})
    df["GLOBULIN"] = df["PROTEIN; TOTAL"] - df["ALBUMIN"]
    df["ALBUMIN/GLOBULIN RATIO"] = df["ALBUMIN"] / df["GLOBULIN"]
    df["BUN/CREATININE RATIO"] = df["BUN"] / df["CREATININE"]
    df["SEQN"] = np.arange(n)
    df["AGE"] = rng.integers(12, 81, n)
    df["SEX"] = np.where(rng.random(n) < 0.5, "male", "female")
    df["PREGNANT"] = (df["SEX"].eq("female") & df["AGE"].between(20, 44) & (rng.random(n) < 0.1))
    df["diabetes"] = rng.choice(["yes", "no", "unknown"], n, p=[0.1, 0.85, 0.05])
    df["nhanes_cycle"] = rng.choice(["2015-2016", "2021-2023"], n)
    return df


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.t = synthetic_reference()

    def test_age_sex_pregnancy_filters(self):
        crit = ReferenceCriteria(age_min=25, age_max=55, sex="female", pregnancy="exclude")
        s, audit = select_reference(self.t, crit)
        self.assertTrue(s["AGE"].between(25, 55).all())
        self.assertTrue(s["SEX"].eq("female").all())
        self.assertFalse(s["PREGNANT"].any())
        self.assertEqual(audit["rows_left"].iloc[-1], len(s))
        self.assertEqual(audit["rows_removed"].sum(), len(self.t) - len(s))

    def test_warns_when_a_condition_is_unknown_for_everyone(self):
        t = self.t.assign(diabetes="unknown")
        with self.assertWarnsRegex(UserWarning, "NOT screened"):
            s, _ = select_reference(t, ReferenceCriteria(exclude_conditions=("diabetes",)))
        self.assertEqual(len(s), len(t))
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            _, audit = select_reference(self.t, ReferenceCriteria(exclude_conditions=("diabetes",)))
        self.assertTrue(audit["step"].str.startswith("keep diabetes unknown").any())

    def test_condition_exclusion_and_unknown_policy(self):
        keep, _ = select_reference(self.t, ReferenceCriteria(exclude_conditions=("diabetes",)))
        self.assertFalse(keep["diabetes"].eq("yes").any())
        self.assertTrue(keep["diabetes"].eq("unknown").any())
        drop, _ = select_reference(self.t, ReferenceCriteria(exclude_conditions=("diabetes",), unknown_conditions="drop"))
        self.assertTrue(drop["diabetes"].eq("no").all())

    def test_cycle_filter(self):
        s, _ = select_reference(self.t, ReferenceCriteria(cycles=("2021-2023",)))
        self.assertTrue(s["nhanes_cycle"].eq("2021-2023").all())

    def test_bad_criteria_rejected(self):
        with self.assertRaises(ValueError):
            ReferenceCriteria(sex="any")
        with self.assertRaises(ValueError):
            ReferenceCriteria(age_min=60, age_max=30)
        with self.assertRaises(ValueError):
            select_reference(self.t, ReferenceCriteria(exclude_conditions=("not_a_column",)))

    def test_missing_demographics_are_not_silently_kept(self):
        t = self.t.copy()
        t.loc[:9, "AGE"] = np.nan
        s, audit = select_reference(t, ReferenceCriteria(age_min=0))
        self.assertEqual(len(s), len(t) - 10)
        self.assertEqual(audit.loc[1, "rows_removed"], 10)


class FitTests(unittest.TestCase):
    def setUp(self):
        self.t = synthetic_reference()

    def test_refit_matches_direct_computation(self):
        crit = ReferenceCriteria(age_min=18, age_max=64)
        s, _ = select_reference(self.t, crit)
        m = fit_reference(s, crit, "14")
        x = transform(s, DIRECT_14)
        np.testing.assert_allclose(m.mean.to_numpy(), x.mean().to_numpy())
        np.testing.assert_allclose(m.sd.to_numpy(), x.std(ddof=1).to_numpy())
        z = ((x - x.mean()) / x.std(ddof=1)).to_numpy()
        np.testing.assert_allclose(m.covariance.to_numpy(), np.cov(z, rowvar=False), atol=1e-12)
        d = np.sqrt(np.einsum("ij,jk,ik->i", z, np.linalg.inv(np.cov(z, rowvar=False)), z))
        np.testing.assert_allclose(m.self_distances, d, rtol=1e-9)
        self.assertAlmostEqual(m.percentiles["P95"], float(np.percentile(d, 95)))
        self.assertEqual(m.rank, 14)

    def test_parameters_change_with_population(self):
        a = fit_reference(select_reference(self.t, ReferenceCriteria(sex="male"))[0], panel="14")
        b = fit_reference(select_reference(self.t, ReferenceCriteria(sex="female"))[0], panel="14")
        self.assertNotEqual(a.n, b.n)
        self.assertFalse(np.allclose(a.mean.to_numpy(), b.mean.to_numpy()))

    def test_17_marker_panel_with_rederived_markers_is_rank_deficient(self):
        m = fit_reference(self.t, panel="17")
        self.assertLess(m.rank, len(PANELS["17"]))
        self.assertEqual(m.condition_number, float("inf"))

    def test_estimators_and_heldout(self):
        for est in ("ledoit_wolf", "mcd"):
            m = fit_reference(self.t, panel="14", estimator=est)
            self.assertEqual(m.rank, 14)
        m = fit_reference(self.t, panel="14", heldout_splits=3)
        self.assertEqual(m.heldout["heldout_splits"], 3)
        self.assertGreater(m.heldout["heldout_exceedance_pct_min"], 1.0)
        self.assertLess(m.heldout["heldout_exceedance_pct_max"], 10.0)

    def test_too_small_reference_rejected(self):
        with self.assertRaises(ValueError):
            fit_reference(self.t.head(50), panel="14")

    def test_scoring(self):
        m = fit_reference(self.t, panel="14")
        prof = self.t.head(3)[DIRECT_14].copy()
        prof.insert(0, "Subject_ID", ["a", "b", "c"])
        prof.loc[2, "ALT"] = np.nan
        sc = m.score(prof, ["Subject_ID"])
        np.testing.assert_allclose(sc["D"].iloc[:2], m.self_distances[:2], rtol=1e-9)
        self.assertTrue(np.isnan(sc["D"].iloc[2]))
        self.assertTrue(sc["empirical_percentile"].iloc[:2].between(0, 100).all())

    def test_parameters_json(self):
        m = fit_reference(self.t, ReferenceCriteria(age_min=25), "14")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "params.json"
            m.to_json(p)
            self.assertIn('"age_min": 25', p.read_text())


class BuilderTests(unittest.TestCase):
    def _fake_files(self):
        b = pd.DataFrame({"SEQN": [1.0, 2.0, 3.0], "LBXSAL": [4.0, 4.2, 4.1], "LBDSAPSI": [60.0, 70.0, 65.0],
                          "LBXSATSI": [20.0] * 3, "LBXSASSI": [21.0] * 3, "LBDSTB": [0.5, 5.397605e-79, 0.6],
                          "LBXSCA": [9.4] * 3, "LBXSC3SI": [25.0] * 3, "LBXSCLSI": [103.0] * 3,
                          "LBDSCR": [0.9] * 3, "LBXSGL": [90.0] * 3, "LBXSKSI": [4.0] * 3,
                          "LBXSTP": [7.0, 7.1, 7.2], "LBXSNASI": [139.0] * 3, "LBXSBU": [13.0] * 3,
                          "LBXSGB": [3.0, np.nan, 3.1]})
        demo = pd.DataFrame({"SEQN": [1.0, 2.0, 3.0], "RIAGENDR": [2.0, 1.0, 2.0], "RIDAGEYR": [30.0, 40.0, 25.0],
                             "RIDEXPRG": [1.0, np.nan, 2.0], "WTMEC2YR": [1000.0] * 3})
        diq = pd.DataFrame({"SEQN": [1.0, 2.0, 3.0], "DIQ010": [2.0, 1.0, 9.0]})
        return {"L40_B.xpt": b, "DEMO_B.xpt": demo, "DIQ_B.xpt": diq}

    def test_build_from_xpt(self):
        files = self._fake_files()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for name in files:
                (d / name).write_bytes(b"")

            def fake_read(path):
                return files[Path(path).name].copy()

            with mock.patch.object(builder, "read_xpt", side_effect=fake_read):
                ref, audit = builder.build_reference(d, d, d)
        # 2001-2002 LBDS* names are read; SEQN 2 has bilirubin exactly 0 -> dropped
        self.assertEqual(sorted(ref["SEQN"]), [1, 3])
        self.assertEqual(ref.loc[ref.SEQN.eq(1), "ALKALINE PHOSPHATASE"].item(), 60.0)
        # globulin is re-derived from TP - ALB, reported value kept for audit
        self.assertAlmostEqual(ref.loc[ref.SEQN.eq(1), "GLOBULIN"].item(), 3.0)
        self.assertEqual(ref.loc[ref.SEQN.eq(1), "PREGNANCY_STATUS"].item(), "yes")
        self.assertEqual(ref.loc[ref.SEQN.eq(3), "PREGNANCY_STATUS"].item(), "no")
        self.assertEqual(ref.loc[ref.SEQN.eq(1), "diabetes"].item(), "no")
        self.assertEqual(ref.loc[ref.SEQN.eq(3), "diabetes"].item(), "unknown")
        self.assertEqual(ref.loc[ref.SEQN.eq(1), "hypertension"].item(), "unknown")
        self.assertIn("complete-case reference rows", set(audit["status"]))

    def test_prepandemic_weight_is_kept_apart(self):
        demo = {"DEMO_I.xpt": pd.DataFrame({"SEQN": [1], "RIAGENDR": [1.0], "RIDAGEYR": [30.0], "RIDEXPRG": [np.nan], "WTMEC2YR": [500.0]}),
                "P_DEMO.xpt": pd.DataFrame({"SEQN": [2], "RIAGENDR": [2.0], "RIDAGEYR": [40.0], "RIDEXPRG": [2.0], "WTMECPRP": [900.0]})}
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for name in demo:
                (d / name).write_bytes(b"")
            with mock.patch.object(builder, "read_xpt", side_effect=lambda p: demo[Path(p).name].copy()):
                out = builder.load_demographics(d, None).set_index("SEQN")
        self.assertEqual(out.loc[1, "WTMEC2YR"], 500.0)
        self.assertTrue(np.isnan(out.loc[1, "WTMECPRP"]))
        self.assertEqual(out.loc[2, "WTMECPRP"], 900.0)
        self.assertTrue(np.isnan(out.loc[2, "WTMEC2YR"]))

    def test_2017_2018_dropped_by_default(self):
        files = self._fake_files()
        files["BIOPRO_J.xpt"] = files.pop("L40_B.xpt").rename(columns={"LBDSAPSI": "LBXSAPSI", "LBDSTB": "LBXSTB", "LBDSCR": "LBXSCR"})
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "BIOPRO_J.xpt").write_bytes(b"")
            with mock.patch.object(builder, "read_xpt", side_effect=lambda p: files[Path(p).name].copy()):
                with self.assertRaises(ValueError):  # nothing left to stack
                    builder.load_biopro(d)
                bio, _ = builder.load_biopro(d, drop_duplicated_cycle=False)
        self.assertEqual(len(bio), 3)


if __name__ == "__main__":
    unittest.main()
