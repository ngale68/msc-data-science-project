"""Unit tests for the complete-record scorer (src/evaluation/score.py)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "evaluation"))
import score  # noqa: E402


def gold(value=1500000.0, period="2025-12-31", metric="turnover", doc="D1", unit="GBP"):
    return {"doc_id": doc, "metric": metric, "period_end": period, "unit": unit, "value": value,
            "raw_label": "Turnover", "raw_value": "1,500,000"}


def pred(value=1500000.0, period="2025-12-31", metric="turnover", doc="D1", unit="GBP",
         raw_value="1,500,000", scale=1):
    return {"doc_id": doc, "metric": metric, "period_end": period, "unit": unit, "value": value,
            "raw_value": raw_value, "scale": scale}


class DateAndRatioTests(unittest.TestCase):
    def test_iso_accepts_iso_and_uk_dates(self):
        self.assertEqual(score.iso("2025-12-31"), "2025-12-31")
        self.assertEqual(score.iso("31/12/2025"), "2025-12-31")
        self.assertEqual(score.iso(""), "")
        self.assertEqual(score.iso("December 2025"), "")

    def test_prf_values_and_zero_division(self):
        p, r, f = score.prf(3, 1, 1)
        self.assertAlmostEqual(p, 0.75)
        self.assertAlmostEqual(r, 0.75)
        self.assertAlmostEqual(f, 0.75)
        self.assertEqual(score.prf(0, 0, 0), (0.0, 0.0, 0.0))
        self.assertEqual(score.prf(0, 5, 0), (0.0, 0.0, 0.0))

    def test_seed_is_read_from_project_config(self):
        self.assertEqual(score.seed(), 20260921)


class MatchingTests(unittest.TestCase):
    def test_exact_complete_record_is_true_positive(self):
        out, used = score.match([pred()], [gold()])
        self.assertEqual(out, [("tp", 0)])
        self.assertEqual(used, {0})

    def test_wrong_period_is_false_positive_and_gold_is_missed(self):
        out, used = score.match([pred(period="2024-12-31")], [gold()])
        self.assertEqual(out[0][0], "fp")
        self.assertEqual(used, set())

    def test_wrong_unit_or_metric_or_document_is_not_matched(self):
        for p in (pred(unit="EUR"), pred(metric="net_assets"), pred(doc="D2")):
            out, _ = score.match([p], [gold()])
            self.assertEqual(out[0][0], "fp", p)

    def test_value_tolerance_follows_stated_precision(self):
        # "1,500" in £'000 is stated to the nearest £1,000, so +/- £500 is accepted.
        rounded = pred(value=1500000.0, raw_value="1,500", scale=1000)
        out, _ = score.match([rounded], [gold(value=1500400.0)])
        self.assertEqual(out[0][0], "tp")
        out, _ = score.match([rounded], [gold(value=1500600.0)])
        self.assertEqual(out[0][0], "fp")
        # A figure stated in whole pounds gets only the 0.5 rounding allowance.
        out, _ = score.match([pred(value=1500001.0)], [gold()])
        self.assertEqual(out[0][0], "fp")

    def test_each_gold_record_can_be_matched_only_once(self):
        out, used = score.match([pred(), pred()], [gold()])
        self.assertEqual([o for o, _ in out], ["tp", "fp"])
        self.assertEqual(len(used), 1)

    def test_dedupe_removes_identical_predictions_only(self):
        preds = [pred(), pred(), pred(period="2024-12-31")]
        self.assertEqual(len(score.dedupe(preds)), 2)

    def test_score_counts_can_be_restricted_to_documents(self):
        preds = [pred(), pred(doc="D2", value=1.0)]
        golds = [gold(), gold(doc="D2")]
        self.assertEqual(score.score_counts(preds, golds), (1, 1, 1))
        self.assertEqual(score.score_counts(preds, golds, {"D1"}), (1, 0, 0))
        self.assertEqual(score.score_counts(preds, golds, {"D2"}), (0, 1, 1))


class DiagnosisTests(unittest.TestCase):
    def test_false_negative_causes(self):
        g = gold()
        self.assertEqual(score.diagnose_fn(g, []), "no_candidate_for_metric")
        self.assertEqual(score.diagnose_fn(g, [pred(period="")]), "value_found_period_missing")
        year_only = dict(pred(period=""), period_year="2025")
        self.assertEqual(score.diagnose_fn(g, [year_only]), "value_found_period_year_only")
        self.assertEqual(score.diagnose_fn(g, [pred(period="2024-12-31")]), "value_found_wrong_period")
        self.assertEqual(score.diagnose_fn(g, [pred(value=7.0)]), "period_found_wrong_value")
        self.assertEqual(score.diagnose_fn(g, [pred(value=7.0, period="2024-12-31")]),
                         "candidate_wrong_value_and_period")

    def test_near_miss_check_tries_common_scales(self):
        unscaled = {"value": None, "numeric_value": "1500"}
        self.assertTrue(score.candidate_matches_value(unscaled, gold()))
        self.assertFalse(score.candidate_matches_value({"value": 2.0, "numeric_value": ""}, gold()))

    def test_false_positive_causes(self):
        status = {("D1", "turnover"): "present", ("D1", "net_assets"): "not_disclosed_exempt"}
        keys = {("D1", "turnover")}
        self.assertEqual(score.diagnose_fp(pred(metric="net_assets"), None, status, keys),
                         "fp_on_non_present_status:not_disclosed_exempt")
        self.assertEqual(score.diagnose_fp(pred(), 0, status, keys), "wrong_value_for_gold_period")
        self.assertEqual(score.diagnose_fp(pred(period="2023-12-31"), None, status, keys),
                         "period_not_in_gold")
        self.assertEqual(score.diagnose_fp(pred(doc="D9"), None, status, keys),
                         "metric_not_in_gold_for_document")


if __name__ == "__main__":
    unittest.main()
