"""Unit tests for turning extractor candidates into scored records (src/evaluation/run_systems.py)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "evaluation"))
import run_systems  # noqa: E402


def rec(**kw):
    base = {"document_id": "D1", "metric_normalized": "turnover", "period_end": "2025-12-31",
            "period_type": "duration", "numeric_value": "1500", "normalized_value": "1500000",
            "unit_normalized": "GBP", "scale_known": True, "raw_label": "Turnover", "raw_value": "1,500",
            "source_type": "table", "source_reference": "table:1:1", "evidence_quote": "Turnover | 1,500",
            "flags": []}
    base.update(kw)
    return base


class ScaleTests(unittest.TestCase):
    def test_scale_is_inferred_from_normalised_value(self):
        self.assertEqual(run_systems.infer_scale(rec()), 1000)
        self.assertEqual(run_systems.infer_scale(rec(numeric_value="1500", normalized_value="1500")), 1)
        self.assertEqual(run_systems.infer_scale(rec(numeric_value="0", normalized_value="0")), 1)
        self.assertIsNone(run_systems.infer_scale(rec(normalized_value="")))
        self.assertIsNone(run_systems.infer_scale(rec(numeric_value="3", normalized_value="7")))


class RecordTests(unittest.TestCase):
    def test_complete_record_is_submitted(self):
        out, ok, why = run_systems.to_record(rec(), "table")
        self.assertTrue(ok)
        self.assertEqual(why, "")
        self.assertEqual((out["value"], out["scale"], out["unit"]), (1500000.0, 1000, "GBP"))

    def test_missing_period_unit_or_scale_is_withheld_with_reason(self):
        cases = {
            "missing_period_end": rec(period_end=""),
            "missing_unit": rec(unit_normalized=""),
            "missing_scale+value": rec(scale_known=False, normalized_value=""),
        }
        for reason, r in cases.items():
            out, ok, why = run_systems.to_record(r, "table")
            self.assertFalse(ok, reason)
            self.assertEqual(why, reason)
            self.assertIn("numeric_value", out)  # kept for near-miss diagnosis

    def test_non_sterling_record_is_kept_in_its_own_currency(self):
        out, ok, _ = run_systems.to_record(rec(unit_normalized="EUR"), "table")
        self.assertTrue(ok)
        self.assertEqual(out["unit"], "EUR")

    def test_fusion_status_becomes_a_flag(self):
        for status, flag in (("agreement", "agreed"), ("conflict", "conflict")):
            out, _, _ = run_systems.to_record(rec(fusion_status=status), "fusion")
            self.assertEqual(out["flags"], [flag])
        out, _, _ = run_systems.to_record(rec(fusion_status="agreement"), "table")
        self.assertEqual(out["flags"], [])

    def test_unknown_flags_are_dropped(self):
        out, _, _ = run_systems.to_record(rec(flags=["unit_from_text", "debug_only"]), "table")
        self.assertEqual(out["flags"], ["unit_from_text"])


if __name__ == "__main__":
    unittest.main()
