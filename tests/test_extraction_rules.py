"""Unit tests for the period-assignment and fusion rules (report Section 4.5)."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import extract_financial_metrics as extractor  # noqa: E402

CURRENT = extractor.latest_period("Profit and loss account for the year ended 31 December 2025")


def cand(metric="turnover", period="2025-12-31", value="1500000", numeric=None, raw="1,500,000",
         unit="GBP"):
    return {"metric_normalized": metric, "period_end": period, "normalized_value": value,
            "numeric_value": numeric if numeric is not None else (value or "1500000"),
            "raw_value": raw, "unit_normalized": unit if value else "", "scale_known": bool(value),
            "period_type": "duration", "flags": []}


class PeriodAssignmentTests(unittest.TestCase):
    def test_full_date_in_column_heading_is_used_directly(self):
        self.assertEqual(extractor.resolve_period("31 December 2025", 0, 2, CURRENT)[::2],
                         ("2025-12-31", "header_date"))

    def test_year_heading_maps_to_current_or_comparative_period(self):
        self.assertEqual(extractor.resolve_period("2025", 1, 2, CURRENT)[0], "2025-12-31")
        self.assertEqual(extractor.resolve_period("2024", 0, 2, CURRENT)[0], "2024-12-31")
        end, _, how = extractor.resolve_period("2019", 0, 2, CURRENT)
        self.assertIsNone(end)
        self.assertEqual(how, "header_year_unmatched")

    def test_column_order_is_used_only_for_one_or_two_amounts(self):
        self.assertEqual(extractor.resolve_period("", 0, 2, CURRENT)[0], "2025-12-31")
        self.assertEqual(extractor.resolve_period("", 1, 2, CURRENT)[0], "2024-12-31")
        end, _, how = extractor.resolve_period("", 0, 4, CURRENT)
        self.assertIsNone(end)
        self.assertEqual(how, "ambiguous_columns")

    def test_no_statement_period_means_no_date(self):
        self.assertEqual(extractor.resolve_period("", 0, 2, None), (None, "", "no_statement_period"))

    def test_one_year_before_handles_leap_day(self):
        self.assertEqual(extractor.one_year_before(date(2024, 2, 29)), date(2023, 2, 28))

    def test_with_dates_sets_start_for_duration_metrics(self):
        c = extractor.with_dates(cand(period=""), "2025-12-31")
        self.assertEqual((c["period_start"], c["period_year"]), ("2025-01-01", "2025"))

    def test_main_period_prefers_most_frequent_end_date(self):
        text = ("year ended 31 March 2025. year ended 31 March 2025. "
                "post balance sheet event on 30 June 2025, year ended 30 June 2025")
        self.assertEqual(extractor.main_period(text).end, date(2025, 3, 31))


class FusionRuleTests(unittest.TestCase):
    def test_first_per_key_keeps_first_complete_record_and_all_incomplete_ones(self):
        out = extractor.first_per_key([cand(), cand(value="9"), cand(period=""), cand(period="")])
        self.assertEqual([c["normalized_value"] for c in out], ["1500000", "1500000", "1500000"])
        self.assertEqual(sum(1 for c in out if not c["period_end"]), 2)

    def test_matching_narrative_marks_agreement(self):
        fused = extractor.fuse_candidates([cand()], [cand(raw="£1,500,000")], None)
        self.assertEqual(fused[0]["fusion_status"], "agreement")
        self.assertIn("agreed", fused[0]["flags"])

    def test_conflict_keeps_table_value(self):
        fused = extractor.fuse_candidates([cand()], [cand(value="1600000", raw="£1,600,000")], None)
        self.assertEqual(len(fused), 1)
        self.assertEqual(fused[0]["normalized_value"], "1500000")
        self.assertEqual(fused[0]["fusion_status"], "conflict")
        self.assertIn("conflict", fused[0]["flags"])

    def test_narrative_fills_metric_missing_from_tables(self):
        narrative = cand(metric="total_assets_less_current_liabilities", value="1100000")
        fused = extractor.fuse_candidates([cand()], [narrative], None)
        self.assertEqual([c["fusion_status"] for c in fused], ["single_source", "narrative_fill"])

    def test_narrative_supplies_missing_table_scale(self):
        table = cand(value="", numeric="1500", raw="1,500")
        narrative = cand(value="1500000", numeric="1.5", raw="£1.5m")
        fused = extractor.fuse_candidates([table], [narrative], None)
        self.assertEqual(fused[0]["normalized_value"], "1500000")
        self.assertEqual(fused[0]["unit_normalized"], "GBP")
        self.assertIn("unit_from_text", fused[0]["flags"])

    def test_filing_wide_unit_statement_supplies_missing_scale(self):
        table = cand(value="", numeric="1500", raw="1,500")
        fused = extractor.fuse_candidates([table], [], ("GBP", 1000))
        self.assertEqual(fused[0]["normalized_value"], "1500000")
        self.assertIn("unit_from_text", fused[0]["flags"])

    def test_candidate_without_period_is_not_completed_by_fusion(self):
        table = cand(value="", numeric="1500", raw="1,500", period="")
        fused = extractor.fuse_candidates([table], [], ("GBP", 1000))
        self.assertEqual(fused[0]["normalized_value"], "")

    def test_fusion_does_not_change_table_only_input(self):
        table = [cand()]
        extractor.fuse_candidates(table, [cand(value="1600000")], None)
        self.assertNotIn("fusion_status", table[0])

    def test_unit_convention_statement_is_read(self):
        soup = extractor.visible_document("<p>All amounts are presented in £'000 unless stated.</p>".encode())
        self.assertEqual(extractor.narrative_unit_convention(soup), ("GBP", 1000))
        self.assertIsNone(extractor.narrative_unit_convention(extractor.visible_document(b"<p>Hello.</p>")))


class EndToEndTests(unittest.TestCase):
    HTML = """<html><body>
    <h2>Profit and loss account for the year ended 31 December 2025</h2>
    <table><tr><td></td><td>2025</td><td>2024</td></tr><tr><td></td><td>£</td><td>£</td></tr>
    <tr><td>Turnover</td><td>1,500,000</td><td>1,200,000</td></tr>
    <tr><td>Profit before taxation</td><td>250,000</td><td>200,000</td></tr></table>
    <h2>Balance sheet as at 31 December 2025</h2>
    <table><tr><td></td><td>2025</td><td>2024</td></tr><tr><td></td><td>£</td><td>£</td></tr>
    <tr><td>Net assets</td><td>900,000</td><td>800,000</td></tr></table>
    <p>During the year the company reported total assets less current liabilities of £1,100,000
    for the period.</p></body></html>""".encode()

    def test_three_systems_on_a_small_filing(self):
        r = extractor.extract(self.HTML, "DOC")
        key = lambda c: (c["metric_normalized"], c["period_end"], c["normalized_value"])  # noqa: E731
        self.assertEqual(r["filing_period_end"], "2025-12-31")
        self.assertEqual(sorted(map(key, r["table_only"])), sorted([
            ("turnover", "2025-12-31", "1500000"), ("turnover", "2024-12-31", "1200000"),
            ("profit_before_tax", "2025-12-31", "250000"), ("profit_before_tax", "2024-12-31", "200000"),
            ("net_assets", "2025-12-31", "900000"), ("net_assets", "2024-12-31", "800000")]))
        self.assertEqual(list(map(key, r["text_only"])),
                         [("total_assets_less_current_liabilities", "2025-12-31", "1100000")])
        added = [c for c in r["fusion"] if c["fusion_status"] == "narrative_fill"]
        self.assertEqual(list(map(key, added)), list(map(key, r["text_only"])))
        self.assertEqual(len(r["fusion"]), 7)

    def test_hidden_content_is_ignored(self):
        prose = ("<p>During the year the company reported net assets of £7,777,777 for the period "
                 "ended 31 December 2025.</p>").encode()
        visible = self.HTML.replace(b"</body>", b"<div>" + prose + b"</div></body>")
        hidden = self.HTML.replace(b"</body>", b'<div style="display:none">' + prose + b"</div></body>")
        values = lambda h: {c["normalized_value"] for c in extractor.extract(h, "DOC")["text_only"]}  # noqa: E731
        self.assertIn("7777777", values(visible))  # control: the sentence is read when visible
        self.assertNotIn("7777777", values(hidden))

if __name__ == "__main__":
    unittest.main()
