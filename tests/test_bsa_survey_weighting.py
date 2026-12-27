import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cross_dataset"))

import run_bsa_survey_weighting_sensitivity as analysis  # noqa: E402
import reference_population as reference  # noqa: E402
import run_reference_population_scenarios as scenarios  # noqa: E402


class SurveyWeightingTests(unittest.TestCase):
    def test_nchs_pooling_uses_cycle_duration_and_is_scale_invariant(self):
        frame = pd.DataFrame(
            {
                "nhanes_cycle": ["2001-2002", "2001-2002", "2017-March 2020"],
                "WTMEC2YR": [10.0, 30.0, np.nan],
                "WTMECPRP": [np.nan, np.nan, 20.0],
            }
        )
        weights, details = analysis.build_survey_weights(frame, "nchs_pooled")
        self.assertAlmostEqual(weights[0], 10.0 * 2.0 / 5.2)
        self.assertAlmostEqual(weights[1], 30.0 * 2.0 / 5.2)
        self.assertAlmostEqual(weights[2], 20.0 * 3.2 / 5.2)
        self.assertAlmostEqual(details["T_years"], 5.2)

        scaled = frame.copy()
        scaled["WTMEC2YR"] *= 7
        scaled["WTMECPRP"] *= 7
        scaled_weights, _ = analysis.build_survey_weights(scaled, "nchs_pooled")
        np.testing.assert_allclose(scaled_weights, weights * 7)

    def test_equal_cycle_weights_give_each_cycle_equal_total_mass(self):
        frame = pd.DataFrame(
            {
                "nhanes_cycle": ["2001-2002"] * 3 + ["2017-March 2020"] * 2,
                "WTMEC2YR": [2.0, 3.0, 5.0, np.nan, np.nan],
                "WTMECPRP": [np.nan, np.nan, np.nan, 4.0, 6.0],
            }
        )
        weights, details = analysis.build_survey_weights(frame, "equal_cycle_weighted")
        self.assertAlmostEqual(weights[:3].sum(), 0.5)
        self.assertAlmostEqual(weights[3:].sum(), 0.5)
        self.assertEqual(details["n_cycles"], 2)

    def test_weight_builder_counts_and_excludes_missing_and_nonpositive_values(self):
        frame = pd.DataFrame(
            {
                "nhanes_cycle": ["2001-2002"] * 4,
                "WTMEC2YR": [np.nan, 0.0, -2.0, 3.0],
            }
        )
        weights, details = analysis.build_survey_weights(frame, "nchs_pooled")
        np.testing.assert_allclose(weights, [0.0, 0.0, 0.0, 3.0])
        self.assertEqual(details["n_weight_missing"], 1)
        self.assertEqual(details["n_weight_nonpositive"], 2)
        self.assertEqual(details["n_weight_excluded"], 3)

    def test_weighted_moments_quantile_and_kish_effective_n_match_analytic_values(self):
        values = np.array([[0.0], [2.0]])
        weights = np.array([1.0, 3.0])
        mean, sd, covariance = analysis.weighted_moments(values, weights)
        np.testing.assert_allclose(mean, [1.5])
        np.testing.assert_allclose(sd, [np.sqrt(0.75)])
        np.testing.assert_allclose(covariance, [[0.75]])
        self.assertAlmostEqual(analysis.kish_effective_sample_size(weights), 1.6)
        np.testing.assert_allclose(
            analysis.weighted_quantile(values[:, 0], weights, [0.5, 0.95]),
            [2.0, 2.0],
        )

    def test_unweighted_reference_reproduces_pr11_p95_for_six_references(self):
        table = pd.read_csv(
            ROOT / "output" / "exploratory" / "nhanes_reference" / "nhanes_reference_linked.csv.gz",
            low_memory=False,
        )
        expected_p95 = {
            "R0": 5.495406,
            "R1": 5.504892,
            "R2": 5.494768,
            "R3": 5.557675,
            "R4": 5.469242,
            "R7": 5.250941,
        }
        for reference_id, expected in expected_p95.items():
            criteria = analysis.REFERENCE_IDS[reference_id]
            selected, _ = reference.select_reference(table, criteria)
            fitted = analysis._fit_unweighted(selected, criteria)
            self.assertAlmostEqual(fitted.percentiles["P95"], expected, places=5)

    def test_psu_bootstrap_repeats_exactly_with_the_fixed_seed(self):
        rng = np.random.default_rng(19)
        values = rng.normal(size=(8, 3))
        profiles = rng.normal(size=(2, 3))
        frame = pd.DataFrame(
            {
                "nhanes_cycle": ["2001-2002"] * 8,
                "SDMVSTRA": [1] * 4 + [2] * 4,
                "SDMVPSU": [1, 1, 2, 2, 1, 1, 2, 2],
            }
        )
        plan = analysis._cluster_plan(frame)
        first = analysis.bootstrap_replicates(
            values,
            np.ones(len(values)),
            profiles,
            method="psu",
            n_iterations=12,
            seed=42,
            cluster_plan=plan,
        )
        second = analysis.bootstrap_replicates(
            values,
            np.ones(len(values)),
            profiles,
            method="psu",
            n_iterations=12,
            seed=42,
            cluster_plan=plan,
        )
        for metric in first:
            np.testing.assert_array_equal(first[metric], second[metric])

    def test_rao_wu_yue_subbootstrap_rescales_two_psus_and_preserves_expected_mass(self):
        frame = pd.DataFrame(
            {
                "nhanes_cycle": ["2001-2002", "2001-2002"],
                "SDMVSTRA": [1, 1],
                "SDMVPSU": [1, 2],
            }
        )
        plan = analysis._cluster_plan(frame)

        class FixedClusterChoice:
            def __init__(self, choice):
                self.choice = choice

            def integers(self, low, high, size):
                self.assertions = (low, high, size)
                return np.array([self.choice], dtype=int)

        outcomes = []
        for choice in (0, 1):
            rng = FixedClusterChoice(choice)
            multiplicity = analysis.psu_bootstrap_multiplicity(len(frame), plan, rng)
            self.assertEqual(rng.assertions, (0, 2, 1))
            np.testing.assert_array_equal(np.sort(multiplicity), [0.0, 2.0])
            self.assertAlmostEqual(multiplicity.sum(), 2.0)
            outcomes.append(multiplicity)
        np.testing.assert_allclose(np.mean(outcomes, axis=0), [1.0, 1.0])
        weighted_masses = [np.dot(outcome, [3.0, 5.0]) for outcome in outcomes]
        self.assertAlmostEqual(np.mean(weighted_masses), 8.0)

        singleton_plan = [(np.array([0]), np.array([0]), 1)]
        singleton = analysis.psu_bootstrap_multiplicity(
            1, singleton_plan, np.random.default_rng(42)
        )
        np.testing.assert_array_equal(singleton, [1.0])


if __name__ == "__main__":
    unittest.main()
