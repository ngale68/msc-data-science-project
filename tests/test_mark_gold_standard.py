import subprocess
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "src" / "annotation" / "mark_gold_standard.py"


class MarkGoldStandardTests(unittest.TestCase):
    def test_help_works_without_docstrings(self):
        result = subprocess.run(
            [sys.executable, "-OO", str(SCRIPT), "--help"],
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Mark gold-standard filings", result.stdout)


if __name__ == "__main__":
    unittest.main()
