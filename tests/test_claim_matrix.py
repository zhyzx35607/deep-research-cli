import html
import json
import unittest
from pathlib import Path

from deep_research.claim_matrix import compare_run, render_html, render_markdown


class ClaimMatrixSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = Path(__file__).parents[1] / "examples" / "renewables-run.json"
        cls.matrix = compare_run(json.loads(fixture.read_text(encoding="utf-8")))

    def test_fixture_compares_sources_and_marks_unanswered_coverage(self):
        self.assertGreater(len(self.matrix.claims), 0)
        self.assertTrue(
            any(
                cell.status == "unanswered"
                for claim in self.matrix.claims
                for cell in claim.cells.values()
            )
        )
        self.assertTrue(
            any(
                {cell.status for cell in claim.cells.values()} >= {"support", "uncertain"}
                or {cell.status for cell in claim.cells.values()} >= {"support", "contradiction"}
                for claim in self.matrix.claims
            )
        )
        statuses = {
            cell.status for claim in self.matrix.claims for cell in claim.cells.values()
        }
        self.assertTrue({"support", "contradiction", "uncertain", "unanswered"} <= statuses)

    def test_reports_include_linked_quote_level_evidence(self):
        evidence = next(
            item
            for claim in self.matrix.claims
            for cell in claim.cells.values()
            for item in cell.evidence
        )
        markdown = render_markdown(self.matrix)
        report = render_html(self.matrix)

        self.assertIn(evidence.quote, markdown)
        self.assertIn(evidence.source_url, markdown)
        self.assertIn(html.escape(evidence.quote), report)
        self.assertIn(html.escape(evidence.source_url), report)


if __name__ == "__main__":
    unittest.main()
