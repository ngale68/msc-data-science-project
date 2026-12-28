import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import extract_financial_metrics as extractor


class ExtractionTests(unittest.TestCase):
    def test_table_extraction_resolves_period_and_currency(self):
        result = extractor.extract("""
            <table>
              <tr><th></th><th>31 December 2025</th></tr>
              <tr><td>Net assets</td><td>£100</td></tr>
            </table>
        """, "filing")
        record = result["table_only"][0]
        self.assertEqual(record["metric_normalized"], "net_assets")
        self.assertEqual(record["normalized_value"], "100")
        self.assertEqual(record["unit_normalized"], "GBP")
        self.assertEqual(record["period_end"], "2025-12-31")

    def test_narrative_extraction_uses_sentence_period(self):
        result = extractor.extract("""
            <p>The company recorded turnover was £100 for the year ended
            31 December 2025 in its annual accounts.</p>
        """, "filing")
        self.assertEqual(result["table_only"], [])
        self.assertEqual(len(result["text_only"]), 1)
        self.assertEqual(result["text_only"][0]["normalized_value"], "100")
        self.assertEqual(result["text_only"][0]["period_end"], "2025-12-31")

    def test_hidden_ixbrl_metadata_is_excluded(self):
        result = extractor.extract("""
            <ix:hidden><p>The company recorded turnover was £900 on
            31 December 2025 in its annual accounts.</p></ix:hidden>
            <p>The company recorded turnover was £100 for the year ended
            31 December 2025 in its annual accounts.</p>
        """, "filing")
        self.assertEqual(len(result["text_only"]), 1)
        self.assertEqual(result["text_only"][0]["normalized_value"], "100")

    def test_fusion_flags_agreement(self):
        result = extractor.extract("""
            <table>
              <tr><th></th><th>31 December 2025</th></tr>
              <tr><td>Turnover</td><td>£100</td></tr>
            </table>
            <p>The company recorded turnover was £100 for the year ended
            31 December 2025 in its annual accounts.</p>
        """, "filing")
        table_record = next(c for c in result["fusion"] if c["source_type"] == "table")
        self.assertEqual(table_record["fusion_status"], "agreement")
        self.assertIn("agreed", table_record["flags"])

    def test_cli_prints_json(self):
        with tempfile.TemporaryDirectory() as directory:
            filing = Path(directory) / "filing.html"
            filing.write_text("<p>Net assets were £100.</p>", encoding="utf-8")
            command = [sys.executable, str(ROOT / "src/extract_financial_metrics.py"),
                       str(filing)]
            completed = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(json.loads(completed.stdout)["document_id"], "filing")


if __name__ == "__main__":
    unittest.main()
