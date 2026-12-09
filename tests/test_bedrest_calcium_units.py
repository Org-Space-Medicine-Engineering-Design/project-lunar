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
    def test_equivalent_unit_casing_is_canonicalized(self):
        self.assertEqual(bedrest_builder.infer_unit("Serum Albumin G/DL"), "g/dL")

    def test_duplicate_icp_mmol_rows_are_removed_but_mmol_only_and_ionized_are_kept(self):
        source = "MR016G_Campaign_1_Nutritional_Status_Assessment_Bone_Marker_Panel.csv"
        total_mg = "Serum Calcium (ICP) mg/dl"
        total_mmol = "Serum Calcium (ICP) mmol/L"
        ionized_raw = "PCBA-Ionized Calcium mmol/L"
        wide_rows = bedrest_builder.rows_from_standard_wide(
            source,
            pd.DataFrame(
                {
                    "Subject": ["C1G0001", "C1G0001"],
                    "Accession Number": [18042, 18045],
                    "Date": ["8/30/2004", "9/6/2004"],
                    "Test_Phase": ["PRE_TEST", "PRE_TEST"],
                    total_mg: [9.6, None],
                    total_mmol: [2.4, 2.5],
                    ionized_raw: [None, 1.3],
                }
            ),
        )
        raw_master = pd.DataFrame(wide_rows)
        cleaned = bedrest_builder.drop_duplicate_total_calcium_units(raw_master)

        self.assertEqual(len(cleaned[cleaned["Unit"].eq("mmol/L") & cleaned["Variable_Raw"].str.contains("Serum Calcium")]), 1)
        self.assertEqual(len(cleaned[cleaned["Unit"].eq("mg/dL") & cleaned["Inspiration4_Variable"].eq("CALCIUM")]), 1)
        ionized = cleaned[cleaned["Inspiration4_Variable"].eq("IONIZED CALCIUM")]
        self.assertEqual(len(ionized), 1)
        self.assertEqual(ionized.iloc[0]["Value_Numeric"], 1.3)
        self.assertEqual(ionized.iloc[0]["Unit"], "mmol/L")

    def test_missingness_table_handles_unobserved_subject_phase_cells(self):
        overlap = pd.DataFrame(
            {
                "Subject_ID": ["C1G0001"],
                "Test_Phase": ["PRE_TEST"],
                "Inspiration4_Variable": ["CALCIUM"],
                "Value_Numeric": [9.6],
            }
        )

        missing, _, subject_time = bedrest_builder.make_missingness_tables(overlap)
        self.assertEqual(missing.loc[0, "Expected"], 9)
        self.assertEqual(missing.loc[0, "Present"], 1)
        self.assertEqual(len(subject_time), 9)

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

    def test_bedrest_loaders_ignore_urinary_calcium_units_outside_panel(self):
        for module in (full_reference, bootstrap_analysis):
            rows = pd.DataFrame(
                [
                    {
                        "Subject_ID": "C1G0001",
                        "Test_Phase": "PRE_TEST",
                        "Inspiration4_Variable": variable,
                        "Value_Numeric": 1.0,
                        "Unit": "panel-unit",
                    }
                    for variable in module.TRUE_17_VARIABLES
                ]
                + [
                    {
                        "Subject_ID": "C1G0001",
                        "Test_Phase": "PRE_TEST",
                        "Inspiration4_Variable": "Urinary Calcium",
                        "Value_Numeric": 201,
                        "Unit": "mg/day",
                    },
                    {
                        "Subject_ID": "C1G0001",
                        "Test_Phase": "PRE_TEST",
                        "Inspiration4_Variable": "Urinary Calcium",
                        "Value_Numeric": 2.4,
                        "Unit": "mmol/day",
                    },
                ]
            )
            with self.subTest(loader=module.__name__):
                with patch.object(module.pd, "read_excel", return_value=rows):
                    result = module.load_bedrest(Path("unused.xlsx"))
                self.assertEqual(len(result), 1)

    def test_final18_aggregator_rejects_multiple_units(self):
        rows = pd.DataFrame(
            {
                "Subject_ID": ["C1G0001"] * 4,
                "Test_Phase": ["PRE_TEST"] * 4,
                "Variable_Canonical": [
                    "CALCIUM",
                    "CALCIUM",
                    "UREA NITROGEN (BUN)",
                    "UREA NITROGEN (BUN)",
                ],
                "Value_Numeric": [9.4, 2.4, 15, 8.5],
                "Unit": ["mg/dL", "mmol/L", "mg/dL", "mmol/L"],
            }
        )

        with self.assertRaisesRegex(AssertionError, "multiple recorded units"):
            final18.prepare_bedrest_wide(rows)

    def test_final18_unit_check_ignores_variables_outside_analysis_panel(self):
        rows = pd.DataFrame(
            {
                "Subject_ID": ["C1G0001", "C1G0001", "C1G0001"],
                "Test_Phase": ["PRE_TEST", "PRE_TEST", "PRE_TEST"],
                "Variable_Canonical": ["CALCIUM", "Urinary Calcium", "Urinary Calcium"],
                "Value_Numeric": [9.6, 201, 2.4],
                "Unit": ["mg/dL", "mg/day", "mmol/day"],
            }
        )

        result = final18.prepare_bedrest_wide(rows)
        self.assertEqual(result.loc[0, "CALCIUM"], 9.6)


if __name__ == "__main__":
    unittest.main()
