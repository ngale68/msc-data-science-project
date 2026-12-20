import sys
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import extract_financial_metrics as extractor


class ExtractionTests(unittest.TestCase):
    def test_comparative_columns_units_and_note_reference(self):
        result = extractor.extract("""
            <table>
              <tr><th></th><th>Note</th><th>31 December 2025</th>
                  <th>31 December 2024</th></tr>
              <tr><td></td><td></td><td>£'000</td><td>£'000</td></tr>
              <tr><td>Profit/(loss) before tax</td><td>4</td>
                  <td>1,250</td><td>(900)</td></tr>
            </table>
        """, "filing")
        records = result["table_only"]
        self.assertEqual(len(records), 2)
        self.assertEqual(
            [(r["normalized_value"], r["unit_normalized"], r["period_end"])
             for r in records],
            [("1250000", "GBP", "2025-12-31"), ("-900000", "GBP", "2024-12-31")],
        )

    def test_narrative_does_not_read_table_or_hidden_xbrl_metadata(self):
        result = extractor.extract("""
            <ix:header><p>Turnover was £800 on 31 December 2025.</p></ix:header>
            <ix:hidden><p>Turnover was £900 on 31 December 2025.</p></ix:hidden>
            <p style="display: none">Turnover was £500 on 31 December 2025.</p>
            <table><tr><td>Turnover</td><td>£100</td></tr></table>
            <p>Turnover was £1.2 million for the year ended 31 December 2025.</p>
        """, "filing")
        self.assertEqual(len(result["table_only"]), 1)
        self.assertEqual(len(result["text_only"]), 1)
        self.assertEqual(result["text_only"][0]["normalized_value"], "1200000.0")
        self.assertEqual(result["text_only"][0]["period_end"], "2025-12-31")

    def test_narrative_context_only_and_explicit_unit_reconciliation(self):
        result = extractor.extract("""
            <table><tr><th></th><th>31 December 2025</th></tr>
              <tr><td>Net assets</td><td>2</td></tr></table>
            <p>Net assets are reported in £'000 as at 31 December 2025.</p>
        """, "filing")
        self.assertEqual(result["text_only"], [])
        self.assertEqual(result["table_only"][0]["unit_normalized"], "")
        fused = result["fusion"][0]
        self.assertEqual(fused["unit_normalized"], "GBP")
        self.assertEqual(fused["normalized_value"], "2000")
        self.assertEqual(len(fused["supporting_references"]), 2)

    def test_amount_in_prose_does_not_define_table_scale(self):
        result = extractor.extract("""
            <table><tr><th></th><th>31 December 2025</th></tr>
              <tr><td>Net assets</td><td>2</td></tr></table>
            <p>Net assets were £2 million as at 31 December 2025.</p>
        """, "filing")
        self.assertEqual(result["fusion"][0]["unit_normalized"], "")
        self.assertEqual(result["fusion"][0]["normalized_value"], "")

    def test_fusion_retains_conflicts_and_agreement(self):
        result = extractor.extract("""
            <table><tr><th></th><th>31 December 2025</th></tr>
              <tr><td>Net assets</td><td>£100</td></tr></table>
            <p>Net assets were £200 as at 31 December 2025.</p>
            <p>Net assets were £100 as at 31 December 2025.</p>
        """, "filing")
        table = result["fusion"][0]
        self.assertEqual(table["fusion_status"], "conflict")
        self.assertEqual(table["supporting_references"], [
            "table[0]/tr[1]/cell[1]", "narrative_element[1]",
        ])
        self.assertEqual(table["conflicting_references"], ["narrative_element[0]"])

    def test_year_only_and_ambiguous_units_remain_incomplete(self):
        result = extractor.extract("""
            <table><tr><th></th><th>2025</th></tr>
              <tr><td>Turnover</td><td>25</td></tr></table>
            <p>Turnover was £25 in 2025.</p>
        """, "filing")
        record = result["table_only"][0]
        self.assertEqual(record["period_year"], "2025")
        self.assertEqual(record["period_end"], "")
        self.assertEqual(record["unit_normalized"], "")
        self.assertEqual(result["fusion"][0]["fusion_status"], "single_source")

    def test_years_and_unrelated_numbers_are_not_narrative_values(self):
        result = extractor.extract(
            "<p>Turnover for the year ended 31 December 2025 increased by 10%.</p>",
            "filing",
        )
        self.assertEqual(result["text_only"], [])
        self.assertEqual(result["narrative_context"][0]["period_end"], "2025-12-31")

    def test_duration_records_need_matching_explicit_start_and_end(self):
        incomplete = extractor.extract("""
            <table><tr><th></th><th>31 December 2025</th></tr>
              <tr><td>Turnover</td><td>£100</td></tr></table>
            <p>Turnover was £100 for the year ended 31 December 2025.</p>
        """, "filing")
        self.assertEqual(incomplete["fusion"][0]["fusion_status"], "single_source")
        complete = extractor.extract("""
            <table><tr><th></th><th>from 1 January 2025 to 31 December 2025</th></tr>
              <tr><td>Turnover</td><td>£100</td></tr></table>
            <p>Turnover was £100 from 1 January 2025 to 31 December 2025.</p>
        """, "filing")
        self.assertEqual(complete["fusion"][0]["fusion_status"], "agreement")
        self.assertEqual(complete["fusion"][0]["period_start"], "2025-01-01")

    def test_unbalanced_parentheses_are_not_amounts(self):
        self.assertIsNone(extractor.amount_in("(200"))
        self.assertIsNone(extractor.amount_in("200)"))
        self.assertIsNone(extractor.amount_in("1,2"))

    def test_explicit_currency_respects_header_scale_and_conflicts(self):
        amount = extractor.amount_in("£20", ("GBP", 1000, "£'000"))
        self.assertEqual(amount["normalized_value"], "20000")
        conflicting = extractor.amount_in("£20", ("EUR", 1000, "€'000"))
        self.assertEqual(conflicting["normalized_value"], "")
        self.assertFalse(conflicting["scale_known"])
        self.assertTrue(conflicting["unit_conflict"])
        invalid = extractor.extract("<p>Turnover was £1,2.</p>", "filing")
        self.assertEqual(invalid["text_only"], [])

    def test_multiple_years_are_not_assigned_one_date(self):
        period = extractor.period_in("31 December 2025 compared with 2024")
        self.assertEqual(period["period_end"], "")

    def test_cli_writes_json_and_protects_existing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            filing = Path(directory) / "filing.html"
            output = Path(directory) / "output.json"
            filing.write_text("<p>Net assets were £100.</p>", encoding="utf-8")
            command = [sys.executable, str(ROOT / "src/extract_financial_metrics.py"),
                       str(filing), "--output", str(output)]
            first = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(first.returncode, 0, first.stderr)
            saved = output.read_text(encoding="utf-8")
            self.assertIn('"text_only"', saved)
            second = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertNotEqual(second.returncode, 0)
            self.assertEqual(output.read_text(encoding="utf-8"), saved)


if __name__ == "__main__":
    unittest.main()
