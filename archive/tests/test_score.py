"""Unit tests for the Candidate schema and score.py, using a tiny hand-made gold file.

Run:  python -m pytest -q
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from accx.schema import Candidate, read_jsonl, stated_precision, write_jsonl  # noqa: E402
import score  # noqa: E402

GOLD = ROOT / "tests" / "fixtures" / "gold_fixture.csv"


# ---------------- schema ----------------
def test_stated_precision():
    assert stated_precision("16,937,774", 1) == 1
    assert stated_precision("(1,234)", 1000) == 1000
    assert stated_precision("6.98", 1_000_000) == pytest.approx(10_000)
    assert stated_precision("7", 1_000_000) == 1_000_000
    assert stated_precision("", 1000) == 1000


@pytest.mark.parametrize("bad", [
    dict(metric="revenue"),
    dict(source="llm"),
    dict(period_end="31/12/2025"),
    dict(unit="USD"),
    dict(scale=100),
    dict(confidence=1.5),
    dict(flags=["made_up"]),
    dict(value=float("nan")),
])
def test_candidate_rejects_bad_values(bad):
    base = dict(doc_id="D", metric="turnover", period_end="2025-12-31", value=1.0, source="table")
    base.update(bad)
    with pytest.raises(ValueError):
        Candidate(**base)


def test_jsonl_round_trip(tmp_path):
    c = Candidate("D", "net_assets", "2025-12-31", -5000.0, "table",
                  raw_value="(5)", scale=1000, flags=["div_layout"])
    p = tmp_path / "x.jsonl"
    write_jsonl(p, [c])
    assert list(read_jsonl(p)) == [c]


def test_jsonl_rejects_unknown_field(tmp_path):
    p = tmp_path / "x.jsonl"
    p.write_text(json.dumps({"doc_id": "D", "metric": "turnover", "period_end": "2025-12-31",
                             "value": 1, "source": "table", "extra": 1}) + "\n")
    with pytest.raises(ValueError, match="x.jsonl:1"):
        list(read_jsonl(p))


# ---------------- scorer ----------------
def fixture_preds():
    C = Candidate
    return [
        # TP via stated precision: "£6.98m" vs 6,982,345 (diff 2,345 <= 5,000)
        C("DEV_A", "turnover", "2025-12-31", 6_980_000, "text", raw_value="6.98", scale=1_000_000),
        # TP, plus a lower-confidence duplicate (FP duplicate)
        C("DEV_A", "turnover", "2024-12-31", 6_100_000, "table", raw_value="6,100,000", confidence=0.9),
        C("DEV_A", "turnover", "2024-12-31", 6_000_000, "table", raw_value="6,000,000", confidence=0.2),
        # sign error: gold is a loss of 250,000
        C("DEV_A", "profit_before_tax", "2025-12-31", 250_000, "table", raw_value="250,000"),
        # scale error: £'000 header missed
        C("DEV_A", "total_assets_less_current_liabilities", "2025-12-31", 3_000, "table", raw_value="3,000"),
        # DEV_A net_assets: no prediction -> FN missed
        # wrong period
        C("DEV_B", "total_assets_less_current_liabilities", "2026-03-30", 45_000, "table", raw_value="45,000"),
        # prediction where gold says exempt
        C("DEV_B", "turnover", "2026-03-31", 10_000, "table", raw_value="10,000"),
        # test-split document: must be ignored on the development split
        C("TEST_C", "turnover", "2025-12-31", 1_000, "table", raw_value="1,000"),
    ]


def run(strict=False):
    docs, pos, absn = score.load_gold(GOLD, "development")
    return score.score(docs, pos, absn, fixture_preds(), abs_tol=1.0, strict=strict)


def test_gold_loading_uses_split_and_iso_dates():
    docs, pos, absn = score.load_gold(GOLD, "development")
    assert docs == {"DEV_A", "DEV_B"}
    assert ("DEV_A", "turnover", "2025-12-31") in pos
    assert absn[("DEV_B", "turnover")] == "not_disclosed_exempt"
    assert absn[("DEV_B", "net_assets")] == "not_found"


def test_micro_counts():
    s, records, per_doc = run()
    m = s["micro"]
    assert (m["tp"], m["fp"], m["fn"]) == (2, 5, 4)
    assert m["precision"] == pytest.approx(2 / 7)
    assert m["recall"] == pytest.approx(2 / 6)
    assert s["n_predictions_out_of_split"] == 1


def test_error_types():
    s, *_ = run()
    assert s["error_types"] == {
        "duplicate": 1,
        "missed": 1,
        "predicted_on_not_disclosed_exempt": 1,
        "scale_error": 2,      # FP + its FN
        "sign_error": 2,
        "wrong_period": 2,
    }
    assert s["false_positives_on_absence_rows"]["not_disclosed_exempt"] == 1


def test_per_metric_and_macro():
    s, *_ = run()
    t = s["per_metric"]["turnover"]
    assert (t["tp"], t["fp"], t["fn"]) == (2, 2, 0)
    na = s["per_metric"]["net_assets"]
    assert (na["tp"], na["fp"], na["fn"]) == (0, 0, 1)
    f1s = [s["per_metric"][m]["f1"] for m in s["per_metric"]]
    assert s["macro_f1_over_metrics"] == pytest.approx(sum(f1s) / 4)


def test_per_field():
    s, *_ = run()
    f = s["per_field"]
    assert (f["value"]["correct"], f["value"]["total"]) == (2, 4)
    assert (f["sign"]["correct"], f["sign"]["total"]) == (3, 4)
    assert (f["period"]["correct"], f["period"]["total"]) == (4, 5)


def test_strict_mode_drops_rounded_text_match():
    s, *_ = run(strict=True)
    assert s["micro"]["tp"] == 1
    assert s["error_types"]["wrong_value"] == 2


def test_per_doc_rows_sum_to_micro():
    s, _, per_doc = run()
    assert sum(r["tp"] for r in per_doc) == s["micro"]["tp"]
    assert sum(r["fp"] for r in per_doc) == s["micro"]["fp"]
    assert sum(r["fn"] for r in per_doc) == s["micro"]["fn"]
    assert len(per_doc) == 2 * 4   # every dev document x every metric, for the bootstrap


def test_test_split_refused_without_flag(tmp_path):
    p = tmp_path / "p.jsonl"
    write_jsonl(p, fixture_preds())
    with pytest.raises(SystemExit):
        score.main(["--gold", str(GOLD), "--pred", str(p), "--split", "test",
                    "--out-dir", str(tmp_path / "o")])


def test_cli_writes_outputs(tmp_path):
    p = tmp_path / "p.jsonl"
    write_jsonl(p, fixture_preds())
    out = tmp_path / "o"
    assert score.main(["--gold", str(GOLD), "--pred", str(p), "--out-dir", str(out)]) == 0
    rep = json.loads((out / "report.json").read_text())
    assert rep["micro"]["tp"] == 2 and len(rep["files"]["gold"]["sha256"]) == 64
    assert (out / "records.csv").exists() and (out / "per_doc.csv").exists()


def test_wrong_period_does_not_relabel_a_separate_miss():
    # DEV_A turnover has 2025 and 2024 gold. Predict only a shifted 2025 date:
    # the 2025 FN is "wrong_period", the 2024 FN stays "missed".
    docs, pos, absn = score.load_gold(GOLD, "development")
    preds = [Candidate("DEV_A", "turnover", "2026-01-01", 6_982_345, "table", raw_value="6,982,345")]
    _, records, _ = score.score(docs, pos, absn, preds, abs_tol=1.0, strict=False)
    fn = {r["period_end"]: r["error_type"] for r in records
          if r["outcome"] == "FN" and r["doc_id"] == "DEV_A" and r["metric"] == "turnover"}
    assert fn == {"2025-12-31": "wrong_period", "2024-12-31": "missed"}
