"""Check automatic exposure limits and safe JPEG export."""

import pathlib
import tempfile
import unittest

import PIL.Image

import scripts.auto_exposure as auto_exposure


class AutoExposureTests(unittest.TestCase):
    """Verify brightness correction and source preservation.

    These cases use synthetic images so camera files are not required.
    """

    def test_dark_and_bright_images_move_toward_middle_gray(self):
        """Brighten dark photos and darken bright photos within two stops."""
        for value, direction in ((70, 1), (210, -1)):
            with self.subTest(value=value):
                image = PIL.Image.new('RGB', (20, 20), (value,) * 3)
                result, stops = auto_exposure.correct_exposure(image)
                self.assertGreater(stops * direction, 0)
                self.assertLessEqual(abs(stops), 2)
                self.assertGreater((result.getpixel((0, 0))[0] - value) * direction, 0)

    def test_black_image_stays_black(self):
        """Keep an image without recoverable signal unchanged."""
        image = PIL.Image.new('RGB', (20, 20))
        result, stops = auto_exposure.correct_exposure(image)
        self.assertEqual(result.tobytes(), image.tobytes())
        self.assertEqual(stops, 0)

    def test_highlights_limit_brightening(self):
        """Do not brighten a dark image that has substantial white highlights."""
        image = PIL.Image.new('RGB', (100, 100), (60,) * 3)
        image.paste('white', (0, 0, 10, 100))
        _, stops = auto_exposure.correct_exposure(image)
        self.assertEqual(stops, 0)

    def test_export_preserves_source_and_refuses_overwrite(self):
        """Resize proportionally and refuse an existing destination."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            source = root / 'photo.png'
            PIL.Image.new('RGB', (100, 50), (70,) * 3).save(source)
            original = source.read_bytes()
            output, _ = auto_exposure.export_photo(source, output_dir=root, max_size=40, quality=95)
            with PIL.Image.open(output) as image:
                self.assertEqual(image.size, (40, 20))
                self.assertTrue(image.info.get('icc_profile'))
            saved = output.read_bytes()
            with self.assertRaisesRegex(ValueError, 'Output already exists'):
                auto_exposure.export_photo(source, output_dir=root, max_size=40, quality=95)
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(output.read_bytes(), saved)
