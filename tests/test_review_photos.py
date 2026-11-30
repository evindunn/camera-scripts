"""Verify local analysis, image pairing, and the paid API boundary."""

import base64
import contextlib
import io
import json
import pathlib
import tempfile
import unittest
import unittest.mock
import urllib.error

import PIL.Image

import scripts.review_photos as reviewer


class ReviewPhotosTests(unittest.TestCase):
    """Check reviewer behavior without sending photos to the API."""

    def test_brightness_measurements_are_not_exposure_grades(self):
        """Measure near-black and near-white JPEG samples and spatial brightness."""
        image = PIL.Image.new("RGB", (30, 30), "black")
        image.paste("white", (15, 0, 30, 30))
        facts = reviewer.measure_exposure(image)
        self.assertEqual(facts["near_black_luminance_le_5_percent"], 50)
        self.assertEqual(facts["near_white_luminance_ge_250_percent"], 50)
        self.assertEqual(facts["grid_3x3_mean_luminance_row_major"], [0, 127.5, 255] * 3)
        self.assertNotIn("exposure_grade", facts)

    def test_request_pairs_each_id_with_its_own_image(self):
        """Keep photo identity, exposure facts, and image content together."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            records = []
            for index in range(2):
                preview = root / f"{index}.jpg"
                preview.write_bytes(f"image-{index}".encode())
                records.append({"id": f"photo_{index}", "filename": f"{index}.CR3",
                                "settings": {"ISO": 100}, "preview": preview.name})
            request = reviewer.build_request(records, output_dir=root, model="vision-model", tokens=3000)
        content = request["input"][0]["content"]
        for index in range(2):
            facts = json.loads(content[index * 2]["text"])
            self.assertEqual(facts["id"], f"photo_{index}")
            self.assertNotIn("preview", facts)
            data = content[index * 2 + 1]["image_url"].split(",", 1)[1]
            self.assertEqual(base64.b64decode(data), f"image-{index}".encode())
        self.assertFalse(request["store"])
        self.assertEqual(request["max_output_tokens"], 3000)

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

    def test_dry_run_never_calls_api(self):
        """Produce local artifacts with no credential and no network call."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            source = root / "photo.CR3"
            source.touch()
            output = root / "review"
            with contextlib.ExitStack() as stack:
                stack.enter_context(unittest.mock.patch.dict("os.environ", {}, clear=True))
                stack.enter_context(unittest.mock.patch("sys.argv", [
                    "review_photos", str(source), "--dry-run", "-o", str(output)
                ]))
                stack.enter_context(unittest.mock.patch.object(reviewer, "prepare_photo", return_value={"id": "photo_0001"}))
                request = stack.enter_context(unittest.mock.patch.object(reviewer, "request_review"))
                stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
                self.assertEqual(reviewer.main(), 0)
                request.assert_not_called()
            self.assertTrue((output / "analysis.json").is_file())
            self.assertFalse((output / "review.md").exists())

    def test_chunked_reviews_and_summary_are_saved(self):
        """Send each photo once, then synthesize completed group reviews."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            sources = [root / f"{index}.CR3" for index in range(3)]
            for source in sources:
                source.touch()
            output = root / "review"
            response = {"status": "completed", "output": [{"type": "message", "content": [
                {"type": "output_text", "text": "Try a lower viewpoint."}
            ]}]}
            with contextlib.ExitStack() as stack:
                stack.enter_context(unittest.mock.patch.dict("os.environ", {"OPENAI_API_KEY": "test-only"}))
                stack.enter_context(unittest.mock.patch("sys.argv", [
                    "review_photos", *(str(source) for source in sources),
                    "--batch-size", "2", "-o", str(output)
                ]))
                stack.enter_context(unittest.mock.patch.object(
                    reviewer, "prepare_photo", side_effect=[{"id": str(index)} for index in range(3)]
                ))
                build = stack.enter_context(unittest.mock.patch.object(reviewer, "build_request", return_value={}))
                request = stack.enter_context(unittest.mock.patch.object(reviewer, "request_review", return_value=response))
                stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
                self.assertEqual(reviewer.main(), 0)
            self.assertEqual([len(call.args[0]) for call in build.call_args_list], [2, 1])
            self.assertEqual(request.call_count, 3)
            self.assertEqual(request.call_args.args[0]["instructions"], reviewer.SUMMARY_PROMPT)
            self.assertIn("Try a lower viewpoint.", (output / "review.md").read_text())
            self.assertTrue((output / "response_summary.json").is_file())

    def test_http_error_does_not_expose_credentials_or_retry(self):
        """Report an HTTP failure without echoing credentials or retrying a paid call."""
        error = urllib.error.HTTPError(reviewer.API_URL, 429, "quota", {}, None)
        with unittest.mock.patch.object(reviewer.urllib.request, "urlopen", side_effect=error) as send:
            with self.assertRaisesRegex(ValueError, "HTTP 429") as failure:
                reviewer.request_review({}, api_key="secret-test-key")
        send.assert_called_once()
        self.assertNotIn("secret-test-key", str(failure.exception))

    def test_incomplete_response_is_rejected(self):
        """Do not present a token-limited response as a complete review."""
        data = io.StringIO('{"status": "incomplete"}')
        with unittest.mock.patch.object(reviewer.urllib.request, "urlopen", return_value=data):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                reviewer.request_review({}, api_key="test-only")

    def test_refused_review_is_rejected(self):
        """Report refusal rather than silently writing an empty report."""
        response = {"output": [{"type": "message", "content": [{"type": "refusal"}]}]}
        with self.assertRaisesRegex(ValueError, "declined"):
            reviewer.response_text(response)


if __name__ == "__main__":
    unittest.main()
