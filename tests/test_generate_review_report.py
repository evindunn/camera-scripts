"""Verify review coverage, image links, and output preservation."""

import contextlib
import copy
import io
import json
import pathlib
import tempfile
import unittest
import unittest.mock

import scripts.generate_review_report as reports
import scripts.review_photos as reviewer


def completed_findings(records: list[dict]) -> dict:
    """Build complete sample findings for report validation tests."""
    findings = reviewer.findings_template(records)
    findings.update({
        "summary": "The subjects are clear; the edges need attention.",
        "strengths": ["Strong leading lines."], "priorities": ["Simplify the background."],
        "exercises": [{"exercise": "Try three viewpoints.", "success_criteria": "A clean subject outline."}],
    })
    for entry in findings["photo_reviews"]:
        entry.update({"what_works": "The fence leads inward.", "exposure": "The shade is deliberate.",
                      "composition": "The bright right edge distracts.", "next_shot": "Move left."})
    return findings


class GenerateReviewReportTests(unittest.TestCase):
    """Check findings validation independently from model-written prose."""

    def setUp(self):
        """Prepare a two-photo manifest with distinct IDs and repeated filenames."""
        self.analysis = {"schema_version": 1, "photos": [
            {"id": "photo_0001", "filename": "same.CR3", "preview": "previews/one.jpg", "settings": {"ISO": 200}},
            {"id": "photo_0002", "filename": "same.CR3", "preview": "previews/two.jpg", "settings": {"ISO": 400}},
        ], "errors": []}
        self.findings = completed_findings(self.analysis["photos"])

    def test_requires_every_photo_exactly_once(self):
        """Reject missing, duplicate, and unknown IDs rather than mislabel photos."""
        variants = [self.findings["photo_reviews"][:1],
                    [self.findings["photo_reviews"][0]] * 2,
                    [{**self.findings["photo_reviews"][0], "id": "unknown"}]]
        for entries in variants:
            with self.subTest(entries=entries):
                findings = {**self.findings, "photo_reviews": entries}
                with self.assertRaises(ValueError):
                    reports.validate_findings(self.analysis, findings)

    def test_empty_template_is_not_a_completed_review(self):
        """Reject an unfilled template and incomplete per-photo advice."""
        with self.assertRaises(ValueError):
            reports.validate_findings(self.analysis, reviewer.findings_template(self.analysis["photos"]))
        incomplete = copy.deepcopy(self.findings)
        incomplete["photo_reviews"][1]["composition"] = ""
        with self.assertRaisesRegex(ValueError, "composition"):
            reports.validate_findings(self.analysis, incomplete)

    def test_report_uses_manifest_order_and_relative_links(self):
        """Match findings by ID and calculate links relative to a custom report path."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            bundle = root / "bundle"
            (bundle / "previews").mkdir(parents=True)
            for photo in self.analysis["photos"]:
                (bundle / photo["preview"]).touch()
            findings = copy.deepcopy(self.findings)
            findings["photo_reviews"].reverse()
            text = reports.render_report(
                self.analysis, findings, bundle_dir=bundle, output=root / "reports" / "review.md"
            )
            self.assertIn("../bundle/previews/one.jpg", text)
            self.assertLess(text.index("## photo_0001"), text.index("## photo_0002"))
            self.assertIn("ISO: 200", text)
            self.assertIn("Success: A clean subject outline.", text)

    def test_rejects_missing_or_external_preview(self):
        """Require preview artifacts inside the prepared bundle."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            for preview in ("missing.jpg", "../outside.jpg"):
                with self.subTest(preview=preview):
                    analysis = copy.deepcopy(self.analysis)
                    analysis["photos"][0]["preview"] = preview
                    with self.assertRaisesRegex(ValueError, "preview"):
                        reports.render_report(analysis, self.findings, bundle_dir=root, output=root / "report.md")

    def test_cli_preserves_existing_report(self):
        """Refuse replacement after successfully rendering a review once."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "previews").mkdir()
            for photo in self.analysis["photos"]:
                (root / photo["preview"]).touch()
            manifest = root / "analysis.json"
            findings = root / "findings.json"
            manifest.write_text(json.dumps(self.analysis))
            findings.write_text(json.dumps(self.findings))
            with unittest.mock.patch("sys.argv", ["report", str(manifest), str(findings)]):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(reports.main(), 0)
                original = (root / "review.md").read_bytes()
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(reports.main(), 1)
            self.assertEqual((root / "review.md").read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
