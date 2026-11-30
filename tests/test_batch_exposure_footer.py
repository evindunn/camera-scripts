"""Check batch argument handling and partial failures."""

import contextlib
import io
import pathlib
import tempfile
import unittest
import unittest.mock

import scripts.batch_exposure_footer as batch


class BatchExposureFooterTests(unittest.TestCase):
    """Verify that all requested sources are processed."""

    def test_one_or_more_sources(self):
        """Accept a single source or multiple source positionals."""
        for sources in (["a.CR3"], ["a.CR3", "b.CR3"]):
            with self.subTest(sources=sources):
                with unittest.mock.patch("sys.argv", ["batch", *sources]):
                    with unittest.mock.patch.object(
                        batch.exposure_footer, "export_photo", return_value=pathlib.Path("out.jpg")
                    ) as export:
                        with contextlib.redirect_stdout(io.StringIO()):
                            self.assertEqual(batch.main(), 0)
                self.assertEqual(
                    export.call_args_list,
                    [unittest.mock.call(pathlib.Path(source)) for source in sources],
                )

    def test_failure_does_not_stop_batch(self):
        """Continue to the next source and report failure for the batch."""
        with unittest.mock.patch("sys.argv", ["batch", "bad.CR3", "good.CR3"]):
            with unittest.mock.patch.object(
                batch.exposure_footer, "export_photo",
                side_effect=[ValueError("missing metadata"), pathlib.Path("good_exposure.jpg")],
            ) as export:
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    with contextlib.redirect_stderr(io.StringIO()) as stderr:
                        self.assertEqual(batch.main(), 1)
        self.assertEqual(export.call_count, 2)
        self.assertIn("bad.CR3", stderr.getvalue())
        self.assertIn("good_exposure.jpg", stdout.getvalue())

    def test_source_is_required(self):
        """Reject an empty source list."""
        with unittest.mock.patch("sys.argv", ["batch"]):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    batch.main()
        self.assertEqual(error.exception.code, 2)

    def test_directory_and_file_inputs(self):
        """Export immediate CR3 children and explicit files in the same batch."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            photos = root / "photos"
            photos.mkdir()
            for name in ("b.cr3", "a.CR3", "ignore.jpg"):
                (photos / name).touch()
            nested = photos / "nested.CR3"
            nested.mkdir()
            (nested / "child.CR3").touch()
            extra = root / "extra.CR3"
            extra.touch()
            with unittest.mock.patch("sys.argv", ["batch", str(photos), str(extra)]):
                with unittest.mock.patch.object(
                    batch.exposure_footer, "export_photo", return_value=root / "out.jpg"
                ) as export:
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(batch.main(), 0)
            self.assertEqual(export.call_args_list, [
                unittest.mock.call(photos / "a.CR3"),
                unittest.mock.call(photos / "b.cr3"),
                unittest.mock.call(extra),
            ])

    def test_empty_directory_does_not_stop_batch(self):
        """Report directories without CR3 files and continue with later sources."""
        with tempfile.TemporaryDirectory() as directory:
            with unittest.mock.patch("sys.argv", ["batch", directory, "good.CR3"]):
                with unittest.mock.patch.object(
                    batch.exposure_footer, "export_photo", return_value=pathlib.Path("out.jpg")
                ) as export:
                    with contextlib.redirect_stdout(io.StringIO()):
                        with contextlib.redirect_stderr(io.StringIO()) as stderr:
                            self.assertEqual(batch.main(), 1)
            export.assert_called_once_with(pathlib.Path("good.CR3"))
            self.assertIn("Directory contains no CR3 files", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
