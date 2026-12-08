import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "bedrest"))
sys.path.insert(0, str(REPO_ROOT / "scripts" / "cross_dataset"))

import build_bedrest_campaign1_overlap_summary as bedrest_builder
import lunar_final18_statistical_comparison as final18
import lunar_full_reference_mahalanobis as full_reference
import mahalanobis_nhanes_i4_br as bootstrap_analysis


class BedRestCalciumUnitTests(unittest.TestCase):
    def test_total_calcium_is_converted_and_ionized_calcium_is_separate(self):
        source = "MR010G_Campaign_1_Ionoized_Calcium.csv"
        total_raw = "Serum Calcium (ICP) mmol/L"
        ionized_raw = "PCBA-Ionized Calcium mmol/L"

        total = bedrest_builder.map_to_inspiration4(
            source, total_raw, bedrest_builder.canonicalize_variable(total_raw), "Serum/Blood/Other"
        )
        ionized = bedrest_builder.map_to_inspiration4(
            source, ionized_raw, bedrest_builder.canonicalize_variable(ionized_raw), "Serum/Blood/Other"
        )

        self.assertEqual(total[0], "CALCIUM")
        self.assertEqual(ionized[0], "IONIZED CALCIUM")
        self.assertEqual(
            bedrest_builder.normalize_measurement(total[0], 2.4, "mmol/L"),
            (2.4 * 4.008, "mg/dL"),
        )
        self.assertEqual(
            bedrest_builder.normalize_measurement(ionized[0], 1.2, "mmol/L"),
            (1.2, "mmol/L"),
        )

        wide_rows = bedrest_builder.rows_from_standard_wide(
            source,
            pd.DataFrame(
                {
                    "Subject": ["C1G0001"],
                    "Test_Phase": ["PRE_TEST"],
                    total_raw: [2.4],
                    ionized_raw: [1.2],
                }
            ),
        )
        wide_measurements = {
            row["Inspiration4_Variable"]: (row["Value_Numeric"], row["Unit"])
            for row in wide_rows
        }
        self.assertEqual(wide_measurements["CALCIUM"], (2.4 * 4.008, "mg/dL"))
        self.assertEqual(wide_measurements["IONIZED CALCIUM"], (1.2, "mmol/L"))

        long_rows = bedrest_builder.rows_from_long_value_file(
            source,
            pd.DataFrame(
                {
                    "Subject": ["C1G0001", "C1G0001"],
                    "Test_Phase": ["PRE_TEST", "PRE_TEST"],
                    "Unit": [total_raw, ionized_raw],
                    "Value": [2.4, 1.2],
                }
            ),
        )
        long_measurements = {
            row["Inspiration4_Variable"]: (row["Value_Numeric"], row["Unit"])
            for row in long_rows
        }
        self.assertEqual(long_measurements["CALCIUM"], (2.4 * 4.008, "mg/dL"))
        self.assertEqual(long_measurements["IONIZED CALCIUM"], (1.2, "mmol/L"))

    def test_bedrest_loaders_reject_multiple_units_before_averaging(self):
        rows = pd.DataFrame(
            {
                "Subject_ID": ["C1G0001", "C1G0001"],
                "Test_Phase": ["PRE_TEST", "PRE_TEST"],
                "Inspiration4_Variable": ["CALCIUM", "CALCIUM"],
                "Value_Numeric": [9.4, 2.4],
                "Unit": ["mg/dL", "mmol/L"],
            }
        )
        for module in (full_reference, bootstrap_analysis):
            with self.subTest(loader=module.__name__):
                with patch.object(module.pd, "read_excel", return_value=rows):
                    with self.assertRaisesRegex(AssertionError, "multiple recorded units"):
                        module.load_bedrest(Path("unused.xlsx"))

    def test_final18_aggregator_rejects_multiple_units(self):
        rows = pd.DataFrame(
            {
                "Subject_ID": ["C1G0001", "C1G0001"],
                "Test_Phase": ["PRE_TEST", "PRE_TEST"],
                "Variable_Canonical": ["CALCIUM", "CALCIUM"],
                "Value_Numeric": [9.4, 2.4],
                "Unit": ["mg/dL", "mmol/L"],
            }
        )

        with self.assertRaisesRegex(AssertionError, "multiple recorded units"):
            final18.prepare_bedrest_wide(rows)


if __name__ == "__main__":
    unittest.main()
