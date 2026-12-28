"""Unit tests for the period resolver (development fixes, Dec 2026)."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from extract_financial_metrics import latest_period, main_period  # noqa: E402


class PeriodResolverTests(unittest.TestCase):
    def test_year_end_phrase(self):
        p = latest_period("Profit and loss account for the year ended 31 December 2025")
        self.assertEqual((p.end, p.prior), (date(2025, 12, 31), date(2024, 12, 31)))

    def test_52_week_range_sets_prior_to_day_before_start(self):
        p = latest_period("Period from 30 December 2024 to 28 December 2025")
        self.assertEqual((p.end, p.prior), (date(2025, 12, 28), date(2024, 12, 29)))

    def test_first_period_range_uses_end_date(self):
        p = main_period("Period 5 March 2025 to 31 December 2025. Period 5 March 2025 to 31 December 2025")
        self.assertEqual(p.end, date(2025, 12, 31))

    def test_no_period(self):
        self.assertIsNone(latest_period("Turnover 1,000 2,000"))


if __name__ == "__main__":
    unittest.main()
