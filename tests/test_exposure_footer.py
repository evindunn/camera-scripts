"""Check footer rendering and CR3 extraction behavior without a camera file."""

import io
import pathlib
import tempfile
import unittest
import unittest.mock

import PIL.Image

import scripts.exposure_footer as footer


class ExposureFooterTests(unittest.TestCase):
    """Check the image and metadata processing contract."""

    def test_footer_preserves_photo_and_adds_white_text(self):
        """Keep photo pixels and place white text on the added black bar."""
        image = PIL.Image.new("RGB", (1200, 800), "red")
        result = footer.add_footer(image, "1/250 s | ISO 100 | f/2.8 | 50 mm")
        self.assertEqual(result.crop((0, 0, 1200, 800)).tobytes(), image.tobytes())
        self.assertGreater(result.height, image.height)
        bar = result.crop((0, 800, result.width, result.height))
        self.assertEqual(bar.getpixel((0, 0)), (0, 0, 0))
        self.assertEqual(bar.getextrema(), ((0, 255), (0, 255), (0, 255)))

    def test_preview_fallback_applies_source_orientation(self):
        """Use PreviewImage when JpgFromRaw is absent and rotate a portrait."""
        buffer = io.BytesIO()
        PIL.Image.new("RGB", (120, 80), "red").save(buffer, format="JPEG")
        with unittest.mock.patch.object(
            footer, "run_exiftool", side_effect=[b"", buffer.getvalue()]
        ):
            result = footer.read_preview(pathlib.Path("photo.CR3"), 6)
        self.assertEqual(result.size, (80, 120))

    def test_missing_metadata_fails(self):
        """Reject photos without all requested settings."""
        with unittest.mock.patch.object(footer, "run_exiftool", return_value=b'[{"ISO": 100}]'):
            with self.assertRaisesRegex(ValueError, "Missing exposure metadata"):
                footer.read_settings(pathlib.Path("photo.CR3"))

    def test_focal_length_is_formatted_in_millimeters(self):
        """Display the actual focal length without redundant decimal zeros."""
        metadata = [{"ExposureTime": "1/250", "ISO": 100, "FNumber": 2.8,
                     "FocalLength": 50.0, "Orientation": 6}]
        with unittest.mock.patch.object(
            footer, "run_exiftool", return_value=footer.json.dumps(metadata).encode()
        ) as reader:
            text, orientation = footer.read_settings(pathlib.Path("photo.CR3"))
        self.assertEqual(text, "1/250 s   |   ISO 100   |   f/2.8   |   50 mm")
        self.assertEqual(orientation, 6)
        self.assertIn("-FocalLength#", reader.call_args.args)

    def test_missing_focal_length_fails(self):
        """Reject metadata that omits focal length."""
        metadata = b'[{"ExposureTime": "1/250", "ISO": 100, "FNumber": 2.8}]'
        with unittest.mock.patch.object(footer, "run_exiftool", return_value=metadata):
            with self.assertRaisesRegex(ValueError, "FocalLength"):
                footer.read_settings(pathlib.Path("photo.CR3"))

    def test_existing_output_is_preserved(self):
        """Refuse to overwrite an existing destination."""
        with tempfile.TemporaryDirectory() as directory:
            source = pathlib.Path(directory) / "photo.CR3"
            destination = pathlib.Path(directory) / "output"
            destination.mkdir()
            output = destination / "photo_exposure.jpg"
            source.touch()
            output.write_bytes(b"keep")
            with unittest.mock.patch.object(pathlib.Path, "cwd", return_value=destination):
                with unittest.mock.patch("sys.argv", ["exposure_footer.py", str(source)]):
                    with unittest.mock.patch("sys.stderr", new_callable=io.StringIO):
                        self.assertEqual(footer.main(), 1)
            self.assertEqual(output.read_bytes(), b"keep")

    def test_default_export_uses_working_directory(self):
        """Write the JPEG in the working directory rather than beside its source."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            source = root / "sources" / "photo.CR3"
            source.parent.mkdir()
            source.touch()
            destination = root / "output"
            destination.mkdir()
            with unittest.mock.patch.object(pathlib.Path, "cwd", return_value=destination):
                with unittest.mock.patch.object(footer.shutil, "which", return_value="exiftool"):
                    with unittest.mock.patch.object(footer, "read_settings", return_value=("50 mm", 1)):
                        with unittest.mock.patch.object(
                            footer, "read_preview", return_value=PIL.Image.new("RGB", (120, 80))
                        ):
                            output = footer.export_photo(source)
            self.assertEqual(output, destination / "photo_exposure.jpg")
            with PIL.Image.open(output) as image:
                self.assertEqual(image.format, "JPEG")
            self.assertFalse(source.with_name("photo_exposure.jpg").exists())


if __name__ == "__main__":
    unittest.main()
