"""Checks on the gold labels, the code freeze and the submitted results.

These tests read the project data and rerun the extraction system in memory
(nothing is written to results/). They take about ten seconds.
"""
import csv
import hashlib
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "evaluation"))
import run_systems  # noqa: E402
import score  # noqa: E402

GOLD_CSV = ROOT / "data" / "annotations" / "gold_standard_template.csv"
FILINGS = ROOT / "data" / "annotations" / "Gold Standard Sample"
FROZEN = ROOT / "archive" / "frozen_20261219"
STATUSES = {"present", "not_disclosed_exempt", "not_applicable_charity", "not_found"}


def gold_rows():
    with GOLD_CSV.open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


class GoldStandardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = gold_rows()

    def test_row_and_status_counts_match_the_report(self):
        self.assertEqual(len(self.rows), 672)
        self.assertEqual(Counter(r["annotation_status"] for r in self.rows), {
            "present": 553, "not_disclosed_exempt": 98, "not_applicable_charity": 12, "not_found": 9})

    def test_split_sizes(self):
        docs = {s: {r["document_id"] for r in self.rows if r["split"] == s} for s in ("development", "test")}
        self.assertEqual({r["split"] for r in self.rows}, {"development", "test"})
        self.assertEqual((len(docs["development"]), len(docs["test"])), (40, 60))
        present = Counter(r["split"] for r in self.rows if r["annotation_status"] == "present")
        self.assertEqual((present["development"], present["test"]), (221, 332))

    def test_no_company_appears_in_both_splits(self):
        split_of = {}
        for r in self.rows:
            self.assertEqual(split_of.setdefault(r["company_number"], r["split"]), r["split"],
                             r["company_number"])
        self.assertEqual(len(split_of), 100)

    def test_every_labelled_filing_is_in_the_sample_folder(self):
        docs = {r["document_id"] for r in self.rows}
        files = {p.stem for p in FILINGS.glob("*.html")}
        self.assertEqual(docs, files)

    def test_present_rows_are_complete_records(self):
        for r in self.rows:
            self.assertIn(r["annotation_status"], STATUSES)
            if r["annotation_status"] != "present":
                continue
            where = (r["document_id"], r["metric_normalized"], r["period_end"])
            float(r["normalized_value"])
            self.assertTrue(score.iso(r["period_end"]), where)
            self.assertTrue(r["unit_normalized"], where)
            self.assertTrue(r["evidence_quote"].strip(), where)

    def test_present_records_are_unique(self):
        keys = Counter((r["document_id"], r["metric_normalized"], score.iso(r["period_end"]))
                       for r in self.rows if r["annotation_status"] == "present")
        self.assertEqual([k for k, n in keys.items() if n > 1], [])


class FreezeTests(unittest.TestCase):
    def test_archived_code_matches_frozen_checksums(self):
        """The code used for the 19 December 2026 test run is archived unchanged."""
        lines = (FROZEN / "checksums.txt").read_text(encoding="utf-8").splitlines()[:4]
        for line in lines:
            digest, name = line.split(maxsplit=1)
            actual = hashlib.sha256((FROZEN / name).read_bytes()).hexdigest()
            self.assertEqual(actual, digest, f"{name} differs from the frozen version")


class SubmittedResultsTests(unittest.TestCase):
    """Rerun the extractor in memory and compare with results/evaluation/<split>."""

    def check_split(self, split):
        out_dir = ROOT / "results" / "evaluation" / split
        complete = {s: [] for s in run_systems.SYSTEMS}
        incomplete = {s: [] for s in run_systems.SYSTEMS}
        for doc in run_systems.split_documents(split):
            result = run_systems.extractor.extract((FILINGS / f"{doc}.html").read_bytes(), doc)
            for system, key in run_systems.SYSTEMS.items():
                for rec in result[key]:
                    record, ok, _ = run_systems.to_record(rec, system)
                    (complete if ok else incomplete)[system].append(record)
        for system in run_systems.SYSTEMS:
            for name, rows in (("predictions", complete[system]), ("incomplete", incomplete[system])):
                saved = (out_dir / f"{name}_{system}.jsonl").read_text(encoding="utf-8").splitlines()
                fresh = [json.dumps(r, ensure_ascii=False) for r in rows]
                self.assertEqual(fresh, saved, f"{split} {name}_{system}.jsonl differs")

        gold, _, _ = score.load_gold(split)
        saved_scores = json.loads((out_dir / "scores.json").read_text(encoding="utf-8"))["systems"]
        for system in score.SYSTEMS:
            preds = score.dedupe(score.read_jsonl(out_dir / f"predictions_{system}.jsonl"))
            tp, fp, fn = score.score_counts(preds, gold)
            s = saved_scores[system]
            self.assertEqual((tp, fp, fn), (s["tp"], s["fp"], s["fn"]), f"{split} {system}")
            self.assertAlmostEqual(score.prf(tp, fp, fn)[2], s["micro_f1"], places=12)

    def test_test_split_results_are_reproduced(self):
        self.check_split("test")

    def test_development_split_results_are_reproduced(self):
        self.check_split("development")

    def test_headline_test_scores(self):
        s = json.loads((ROOT / "results/evaluation/test/scores.json").read_text(encoding="utf-8"))
        f1 = {k: round(v["micro_f1"], 3) for k, v in s["systems"].items()}
        self.assertEqual(f1, {"table": 0.838, "text": 0.127, "fusion": 0.848})
        self.assertEqual(round(s["paired_differences"]["fusion_minus_table"]["observed"], 3), 0.010)


if __name__ == "__main__":
    unittest.main()
