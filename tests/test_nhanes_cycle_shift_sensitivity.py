"""Tests for exploratory NHANES cycle-shift and cycle-policy checks."""
import sys
import unittest
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cross_dataset"))

import run_nhanes_cycle_shift_sensitivity as analysis  # noqa: E402


class CycleShiftFunctionTests(unittest.TestCase):
    def test_between_cycle_r2_matches_analytical_value(self):
        values = [0.0, 2.0, 1.0, 3.0]
        cycles = ["A", "A", "B", "B"]
        self.assertAlmostEqual(analysis.between_cycle_r2(values, cycles), 20.0)

    def test_age_sex_adjustment_recovers_cycle_effect(self):
        ages = np.array([20, 30, 40, 50, 25, 35, 45, 55], dtype=float)
        sexes = np.array(["male", "female"] * 4)
        cycles = np.array(["1999-2000"] * 4 + ["2001-2002"] * 4)
        values = 0.2 * ages + 3.0 * (sexes == "female") + 4.0 * (cycles == "2001-2002")
        shifts, partial_r2 = analysis.age_sex_adjusted_cycle_shifts(
            values, ages, sexes, cycles, scale=2.0
        )
        self.assertAlmostEqual(shifts["1999-2000"], -1.0)
        self.assertAlmostEqual(shifts["2001-2002"], 1.0)
        self.assertAlmostEqual(partial_r2, 100.0)

    def test_duration_pooled_weights_apply_cycle_specific_factors(self):
        frame = pd.DataFrame({
            "nhanes_cycle": ["1999-2000", "1999-2000", "2017-March 2020"],
            "WTMEC2YR": [10.0, 20.0, np.nan],
            "WTMECPRP": [np.nan, np.nan, 30.0],
        })
        weights, audit = analysis.duration_pooled_weights(frame)
        np.testing.assert_allclose(weights, [20.0 / 5.2, 40.0 / 5.2, 96.0 / 5.2])
        self.assertEqual(audit["T_years"], 5.2)
        self.assertEqual(audit["n_weight_valid"], 3)


class IntegratedCycleAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = analysis.run_analysis()

    def test_r1_raw_cycle_shifts_reproduce_pr11_benchmark(self):
        shifts = self.results["cycle_shifts"]
        r1 = shifts[shifts["reference_population"].eq("R1")]
        self.assertEqual(len(r1), len(analysis.CYCLE_ORDER) * len(analysis.DIRECT_MARKERS))
        analysis._raw_cycle_shift_benchmark(shifts)

    def test_raw_cycle_shifts_are_centered_within_each_population(self):
        shifts = self.results["cycle_shifts"]
        for (reference_id, marker), group in shifts.groupby(
            ["reference_population", "marker"]
        ):
            centered_mean = np.average(
                group["raw_unweighted_shift_sd"],
                weights=group["N_cycle"],
            )
            self.assertAlmostEqual(
                centered_mean,
                0.0,
                delta=1e-12,
                msg=f"{reference_id}/{marker} raw shifts are not centered",
            )
        self.assertEqual(
            shifts.groupby("reference_population")["marker"].nunique().to_dict(),
            {"R1": 14, "R2": 14, "R7": 14},
        )

    def test_all_cycle_reference_benchmarks_match_pr11(self):
        checks = self.results["benchmark_checks"]
        self.assertEqual(set(checks), {"R1", "R2", "R7"})
        self.assertEqual({name: int(row["N"]) for name, row in checks.items()}, {
            "R1": 73_478,
            "R2": 45_035,
            "R7": 26_846,
        })
        self.assertAlmostEqual(checks["R1"]["P95"], 5.50489216808, places=10)
        self.assertAlmostEqual(checks["R2"]["P95"], 5.49476839435, places=10)
        self.assertAlmostEqual(checks["R7"]["P95"], 5.25094081215, places=10)

    def test_endpoint_deltas_cover_all_three_populations_and_markers(self):
        deltas = self.results["endpoint_deltas"]
        self.assertEqual(len(deltas), len(analysis.REFERENCE_IDS) * len(analysis.DIRECT_MARKERS))
        self.assertEqual(set(deltas["reference_population"]), set(analysis.REFERENCE_IDS))
        self.assertTrue(deltas.groupby("reference_population")["marker"].nunique().eq(14).all())
        r1_calcium = deltas[
            deltas["reference_population"].eq("R1") & deltas["marker"].eq("CALCIUM")
        ].iloc[0]
        self.assertAlmostEqual(r1_calcium["delta_raw_unweighted_sd"], 0.324605942677, places=10)

    def test_loco_and_era_cycle_counts_are_conserved(self):
        summary = self.results["policy_summary"]
        table = self.results["reference_table"]
        for reference_id in ("R1", "R2"):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                reference_rows, _ = analysis.reference.select_reference(
                    table, analysis.REFERENCE_CRITERIA[reference_id]
                )
            complete = analysis.reference.transform(
                reference_rows, analysis.DIRECT_MARKERS
            ).notna().all(axis=1)
            reference_rows = reference_rows.loc[complete]
            all_n = int(summary.loc[
                summary["reference_population"].eq(reference_id)
                & summary["cycle_policy"].eq("all_11_cycles"), "N"
            ].iloc[0])
            for row in summary[
                summary["reference_population"].eq(reference_id)
                & summary["cycle_policy"].eq("leave_one_cycle_out")
            ].itertuples(index=False):
                cycle_n = int(reference_rows["nhanes_cycle"].eq(row.cycle_left_out).sum())
                self.assertEqual(all_n - int(row.N), cycle_n)
        for reference_id in analysis.REFERENCE_IDS:
            part = summary[summary["reference_population"].eq(reference_id)].set_index("cycle_policy")
            self.assertEqual(
                int(part.loc["era_1999_2016", "N"] + part.loc["era_2017_2023", "N"]),
                int(part.loc["all_11_cycles", "N"]),
            )

    def test_summary_exceedances_match_profile_scores(self):
        analysis.validate_summary_exceedances(
            self.results["policy_summary"], self.results["crew_scores"]
        )
        self.assertEqual(len(self.results["crew_scores"]), 18 * 26)


if __name__ == "__main__":
    unittest.main()
