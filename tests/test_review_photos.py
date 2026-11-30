"""Check deterministic review bundles without API credentials or network calls."""

import contextlib
import io
import json
import pathlib
import tempfile
import unittest
import unittest.mock

import PIL.Image

import scripts.review_photos as reviewer


def fake_photo(source: pathlib.Path, *, photo_id: str, output_dir: pathlib.Path) -> dict:
    """Create a local preview record without requiring a real RAW fixture."""
    preview = output_dir / f"{photo_id}.jpg"
    PIL.Image.new("RGB", (120, 80), "gray").save(preview)
    return {"id": photo_id, "filename": source.name, "preview": preview.name, "settings": {"ISO": 200}}


class ReviewPhotosTests(unittest.TestCase):
    """Verify image preparation, identity, and partial failures."""

    def test_brightness_measurements_are_not_exposure_grades(self):
        """Measure JPEG dark and bright areas without assigning an exposure grade."""
        image = PIL.Image.new("RGB", (30, 30), "black")
        image.paste("white", (15, 0, 30, 30))
        facts = reviewer.measure_exposure(image)
        self.assertEqual(facts["near_black_luminance_le_5_percent"], 50)
        self.assertEqual(facts["near_white_luminance_ge_250_percent"], 50)
        self.assertEqual(facts["grid_3x3_mean_luminance_row_major"], [0, 127.5, 255] * 3)
        self.assertNotIn("exposure_grade", facts)

    def test_metadata_is_allowlisted(self):
        """Exclude location, serial numbers, and source paths from prepared facts."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            preview = root / "preview.jpg"
            PIL.Image.new("RGB", (30, 20), "gray").save(preview)
            metadata = [{"ISO": 200, "GPSPosition": "private", "SerialNumber": "private",
                         "SourceFile": "/private/source.CR3"}]
            with unittest.mock.patch.object(reviewer.raw_to_jpeg_web, "export_photo", return_value=preview):
                with unittest.mock.patch.object(
                    reviewer.exposure_footer, "run_exiftool", return_value=json.dumps(metadata).encode()
                ):
                    record = reviewer.prepare_photo(
                        pathlib.Path("source.CR3"), photo_id="photo_0001", output_dir=root
                    )
            self.assertEqual(record["settings"], {"ISO": 200})

    def test_bundle_needs_no_credentials_and_keeps_duplicate_names_distinct(self):
        """Create a complete local bundle for same-named files from two folders."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            sources = []
            for name in ("first", "second"):
                folder = root / name
                folder.mkdir()
                source = folder / "photo.CR3"
                source.touch()
                sources.append(source)
            output = root / "bundle"
            with contextlib.ExitStack() as stack:
                stack.enter_context(unittest.mock.patch.dict("os.environ", {}, clear=True))
                stack.enter_context(unittest.mock.patch("sys.argv", [
                    "review_photos", *(str(source) for source in sources), str(sources[0]), "-o", str(output)
                ]))
                prepare = stack.enter_context(unittest.mock.patch.object(reviewer, "prepare_photo", side_effect=fake_photo))
                stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
                self.assertEqual(reviewer.main(), 0)
            self.assertEqual(prepare.call_count, 2)
            manifest = json.loads((output / "analysis.json").read_text())
            template = json.loads((output / "findings.template.json").read_text())
            ids = [photo["id"] for photo in manifest["photos"]]
            self.assertEqual(ids, ["photo_0001", "photo_0002"])
            self.assertEqual([entry["id"] for entry in template["photo_reviews"]], ids)
            self.assertEqual(manifest["contact_sheets"][0]["photo_ids"], ids)
            with PIL.Image.open(output / manifest["contact_sheets"][0]["path"]) as sheet:
                self.assertEqual(sheet.size, (1280, 270))
            for photo in manifest["photos"]:
                self.assertTrue((output / photo["preview"]).is_file())
            self.assertFalse((output / "review.md").exists())

    def test_partial_failure_is_recorded_without_losing_other_photos(self):
        """Save successful photos and extraction errors, returning a failure status."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            output = root / "bundle"
            good = {"id": "photo_0002", "filename": "good.CR3", "preview": "good.jpg"}
            with contextlib.ExitStack() as stack:
                stack.enter_context(unittest.mock.patch("sys.argv", [
                    "review_photos", "bad.CR3", "good.CR3", "-o", str(output)
                ]))
                stack.enter_context(unittest.mock.patch.object(
                    reviewer, "prepare_photo", side_effect=[ValueError("No JPEG preview"), good]
                ))
                stack.enter_context(unittest.mock.patch.object(reviewer, "make_contact_sheets", return_value=[]))
                stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
                self.assertEqual(reviewer.main(), 1)
            manifest = json.loads((output / "analysis.json").read_text())
            self.assertEqual(manifest["photos"], [good])
            self.assertEqual(manifest["errors"][0]["filename"], "bad.CR3")
            template = json.loads((output / "findings.template.json").read_text())
            self.assertEqual([entry["id"] for entry in template["photo_reviews"]], ["photo_0002"])

    def test_contact_sheets_cover_more_than_one_page(self):
        """Include each ID exactly once across multiple contact sheets."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            records = [fake_photo(pathlib.Path("photo.CR3"), photo_id=f"photo_{index:04d}", output_dir=root)
                       for index in range(13)]
            sheets = reviewer.make_contact_sheets(records, root)
            self.assertEqual([len(sheet["photo_ids"]) for sheet in sheets], [12, 1])
            self.assertEqual([photo_id for sheet in sheets for photo_id in sheet["photo_ids"]],
                             [record["id"] for record in records])


if __name__ == "__main__":
    unittest.main()
