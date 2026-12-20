import sys
import unittest
from pathlib import Path

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/preprocessing"))

import audit_discovery_corpus as audit


class DiscoveryCorpusAuditTests(unittest.TestCase):
    def test_numeric_statement_rows_are_detected_by_metric(self):
        soup = BeautifulSoup(
            """
            <table>
              <tr><td>Turnover</td><td>4</td><td>54,064,216</td><td>56,816,386</td></tr>
              <tr><td>Profit/(loss) on ordinary activities before taxation</td>
                  <td>(2,000)</td><td>1,500</td></tr>
              <tr><td>Total assets less current liabilities</td><td>35,691,099</td></tr>
              <tr><td>Net assets</td><td>31,131,188</td></tr>
            </table>
            """,
            "html.parser",
        )

        evidence = audit.table_row_evidence(soup)
        detected = {
            row["metric_id"]
            for row in evidence
            if row["evidence_status"] == "numeric_amount_detected"
        }

        self.assertEqual(
            detected,
            {
                "turnover",
                "profit_before_tax",
                "total_assets_less_current_liabilities",
                "net_assets",
            },
        )
        self.assertEqual(
            evidence[1]["candidate_value_cells"],
            "(2,000) | 1,500",
        )

    def test_table_row_reference_uses_row_index_within_its_table(self):
        soup = BeautifulSoup(
            """
            <table>
              <tr><td>Cover</td></tr>
              <tr><td>Notes</td></tr>
            </table>
            <table>
              <tr><td>Turnover</td><td>£1,000</td></tr>
            </table>
            """,
            "html.parser",
        )

        evidence = audit.table_row_evidence(soup)
        turnover = next(row for row in evidence if row["metric_id"] == "turnover")

        self.assertEqual(turnover["source_reference"], "table[1]/tr[0]")

    def test_revised_and_htm_filenames_keep_company_and_period(self):
        from tempfile import TemporaryDirectory

        from pathlib import Path

        filenames = (
            "Prod224_2611_OC381579_20251231_revised_20261103123132.html",
            "Prod224_2611_SC442212_20260228.htm",
        )
        with TemporaryDirectory() as temp_dir:
            for filename in filenames:
                with self.subTest(filename=filename):
                    path = Path(temp_dir) / filename
                    path.write_text(
                        "<p>Year ended 31 December 2025</p>", encoding="utf-8"
                    )
                    summary, _ = audit.audit_filing(path)
                    self.assertTrue(summary["filename_parse_valid"])
                    self.assertEqual(summary["company_number"], filename.split("_")[2])
                    self.assertEqual(summary["filename_period"], filename.split("_")[3].split(".")[0])

    def test_positioned_rows_are_detected(self):
        soup = BeautifulSoup(
            """
            <div class="portraitPage">
              <div class="clb" style="top:153.47pt;left:46pt;">Turnover</div>
              <div class="crb" style="top:153.47pt;left:250pt;">£1,000</div>
              <div class="crb" style="top:153.47pt;left:350pt;">£900</div>
            </div>
            """,
            "html.parser",
        )

        evidence = audit.positioned_row_evidence(soup)

        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0]["metric_id"], "turnover")
        self.assertEqual(evidence[0]["evidence_status"], "numeric_amount_detected")

    def test_accounts_form_rows_are_detected(self):
        soup = BeautifulSoup(
            """
            <div class="af-page af-Normal">
              <div style="position:relative;height:0.28in;">
                <div class="af-cell af-Heading">Total assets less current liabilities</div>
                <div class="af-cell af-Normal" style="text-align:right;">2,713</div>
                <div class="af-cell af-Normal" style="text-align:right;">9,491</div>
              </div>
              <div style="position:relative;height:0.28in;">
                <div class="af-cell af-Heading">Net current assets</div>
                <div class="af-cell af-Normal" style="text-align:right;">1,250</div>
              </div>
            </div>
            """,
            "html.parser",
        )

        evidence = audit.accounts_form_row_evidence(soup)
        total_assets = next(
            row for row in evidence
            if row["metric_id"] == "total_assets_less_current_liabilities"
        )
        net_current = next(
            row for row in evidence if row["raw_label"] == "Net current assets"
        )

        self.assertEqual(total_assets["candidate_value_cells"], "2,713 | 9,491")
        self.assertEqual(
            total_assets["evidence_source"],
            "accounts_form_statement_row",
        )
        self.assertEqual(
            net_current["candidate_type"],
            "net_current_subtotal_context_only",
        )

    def test_narrative_candidate_is_not_counted_as_statement_row(self):
        soup = BeautifulSoup(
            "<p>Turnover increased to £53.7m during the year.</p>",
            "html.parser",
        )

        self.assertEqual(audit.table_row_evidence(soup), [])
        candidates = audit.narrative_value_candidates(soup)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["metric_id"], "turnover")
        self.assertEqual(candidates[0]["evidence_status"], "manual_review_required")

    def test_operating_profit_is_flagged_as_conditional_pbt(self):
        soup = BeautifulSoup(
            "<table><tr><td>Operating profit</td><td>1,250</td></tr></table>",
            "html.parser",
        )

        evidence = audit.table_row_evidence(soup)

        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0]["metric_id"], "profit_before_tax")
        self.assertEqual(evidence[0]["candidate_type"], "operating_profit_needs_context")

    def test_operating_profit_followed_by_tax_is_separate_conditional_candidate(self):
        soup = BeautifulSoup(
            """
            <table>
              <tr><td>Operating profit</td><td>1,250</td></tr>
              <tr><td>Tax on profit/(loss)</td><td>(250)</td></tr>
            </table>
            """,
            "html.parser",
        )

        evidence = audit.table_row_evidence(soup)

        operating_profit = next(
            row for row in evidence if row["raw_label"] == "Operating profit"
        )
        self.assertEqual(
            operating_profit["candidate_type"],
            "operating_profit_tax_adjacent_candidate",
        )

    def test_operating_profit_with_intervening_row_remains_unconfirmed(self):
        soup = BeautifulSoup(
            """
            <table>
              <tr><td>Operating profit</td><td>1,250</td></tr>
              <tr><td>Interest receivable</td><td>100</td></tr>
              <tr><td>Tax on profit</td><td>(250)</td></tr>
            </table>
            """,
            "html.parser",
        )

        evidence = audit.table_row_evidence(soup)
        operating_profit = next(
            row for row in evidence if row["raw_label"] == "Operating profit"
        )
        self.assertEqual(
            operating_profit["candidate_type"],
            "operating_profit_needs_context",
        )

    def test_small_single_number_is_not_assumed_to_be_an_amount(self):
        status, values = audit.assess_value_cells(["4"])

        self.assertEqual(status, "ambiguous_small_or_note_number")
        self.assertEqual(values, ["4"])

    def test_charity_income_is_not_inferred_as_turnover(self):
        self.assertIsNone(audit.metric_for_label("Income from donations"))
        self.assertIsNone(audit.metric_for_label("Charitable activities income"))

    def test_registered_charity_sofa_gets_conditional_turnover_and_pbt_guidance(self):
        signals = audit.rule_signals(
            "Registered charity number 123456. Statement of Financial Activities. "
            "Income from donations and charitable activities."
        )

        self.assertTrue(signals["charity_turnover_pbt_review"])
        self.assertFalse(signals["turnover_pbt_exemption_candidate"])

    def test_section_444_omission_is_an_exemption_candidate(self):
        signals = audit.rule_signals(
            "As permitted by section 444 (5A), the directors have not delivered "
            "a copy of the Profit and Loss Account."
        )

        self.assertTrue(signals["turnover_pbt_exemption_candidate"])

    def test_has_not_been_delivered_omission_wording_is_detected(self):
        text = (
            "The profit and loss account has not been delivered to the Registrar."
        )
        signals = audit.rule_signals(text)

        self.assertTrue(audit.PNL_OMISSION_PATTERN.search(text))
        self.assertTrue(signals["turnover_pbt_exemption_candidate"])

    def test_income_statement_not_required_to_be_included_is_detected(self):
        text = (
            "The income statement is not required to be included in the accounts."
        )

        self.assertTrue(audit.PNL_OMISSION_PATTERN.search(text))

    def test_no_movement_explaining_omitted_statement_is_an_exemption_candidate(self):
        signals = audit.rule_signals(
            "The income statement was not prepared because there was no movement "
            "during the year."
        )

        self.assertTrue(signals["turnover_pbt_exemption_candidate"])

    def test_section_408_does_not_override_available_group_results(self):
        signals = audit.rule_signals(
            "Under section 408 the company profit and loss account is not included. "
            "The consolidated statement of comprehensive income is presented."
        )

        self.assertTrue(signals["section_408_omission"])
        self.assertTrue(signals["group_income_statement"])
        self.assertFalse(signals["turnover_pbt_exemption_candidate"])

    def test_section_408_without_confirmed_group_results_stays_for_review(self):
        signals = audit.rule_signals(
            "The company's profit and loss account is not included under section 408."
        )

        self.assertTrue(signals["section_408_omission"])
        self.assertFalse(signals["group_income_statement"])
        self.assertFalse(signals["turnover_pbt_exemption_candidate"])

    def test_llp_result_requires_members_tax_liability_context(self):
        signals = audit.rule_signals(
            "This is an LLP. The result is before members' remuneration and profit shares. "
            "Tax on profits is the personal liability of the members."
        )

        self.assertTrue(signals["llp_members_tax_rule_candidate"])
        self.assertFalse(signals["llp_members_tax_context_missing"])

    def test_micro_entity_exemption_requires_balance_sheet_only_contents_signal(self):
        signals = audit.rule_signals(
            "Contents Balance Sheet 1 Notes 2. "
            "Prepared under the micro-entities regime."
        )

        self.assertTrue(signals["balance_sheet_only_contents"])
        self.assertTrue(signals["turnover_pbt_exemption_candidate"])

    def test_net_current_subtotal_is_context_not_target_value(self):
        evidence = audit.table_row_evidence(
            BeautifulSoup(
                "<table><tr><td>Net current assets</td><td>273,477</td></tr></table>",
                "html.parser",
            )
        )

        self.assertEqual(evidence[0]["metric_id"], "total_assets_less_current_liabilities")
        self.assertEqual(
            evidence[0]["candidate_type"],
            "net_current_subtotal_context_only",
        )

    def test_charity_funds_need_reconciliation_before_net_assets_mapping(self):
        evidence = audit.table_row_evidence(
            BeautifulSoup(
                "<table><tr><td>Total charity funds</td><td>9,248,345</td></tr></table>",
                "html.parser",
            )
        )

        self.assertEqual(evidence[0]["metric_id"], "net_assets")
        self.assertEqual(
            evidence[0]["candidate_type"],
            "charity_funds_needs_reconciliation",
        )

    def test_total_net_assets_variants_are_recognized(self):
        for label in ("Total net assets", "Total net assets (liabilities):"):
            with self.subTest(label=label):
                self.assertEqual(audit.metric_for_label(label), "net_assets")

    def test_split_net_assets_liabilities_label_is_recognized(self):
        soup = BeautifulSoup(
            """
            <table>
              <tr><td>Net assets/</td><td>(liabilities)</td><td>12,500</td></tr>
            </table>
            """,
            "html.parser",
        )

        evidence = audit.table_row_evidence(soup)

        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0]["metric_id"], "net_assets")
        self.assertEqual(evidence[0]["candidate_value_cells"], "12,500")

    def test_parent_dormant_wording_is_not_company_dormancy(self):
        self.assertFalse(
            audit.company_dormancy_detected(
                "The parent HWB Ventures Limited is a dormant company."
            )
        )
        self.assertTrue(
            audit.company_dormancy_detected(
                "The company remained dormant throughout the year."
            )
        )


if __name__ == "__main__":
    unittest.main()
