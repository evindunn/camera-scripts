"""Check the CineStill 800T preset with synthetic previews."""

import pathlib
import tempfile
import unittest
import unittest.mock

import PIL.Image

import scripts.cinestill_800t as cinestill


class CineStillTests(unittest.TestCase):
    """Verify color, halation, and export behavior.

    Each test uses an in-memory RGB preview.
    """

    def test_split_toning(self):
        """Check cool shadows and warm highlights on neutral gray."""
        image = PIL.Image.new('RGB', (2, 1))
        image.putdata([(64, 64, 64), (192, 192, 192)])
        result = cinestill.colorize(image)
        red, green, blue = result.getpixel((0, 0))
        self.assertTrue(red < green < blue)
        red, green, blue = result.getpixel((1, 0))
        self.assertTrue(red > green > blue)

    def test_halation(self):
        """Check that red glow stays near the bright edge."""
        image = PIL.Image.new('RGB', (40, 10))
        image.paste('white', (20, 0, 40, 10))
        result = cinestill.colorize(image)
        self.assertEqual(result.getpixel((0, 5)), (0, 0, 0))
        self.assertGreater(result.getpixel((19, 5))[0], 0)
        self.assertEqual(result.getpixel((20, 5)), (255, 255, 255))

    def test_export(self):
        """Check output naming, resizing, and overwrite protection."""
        preview = PIL.Image.new('RGB', (40, 20))
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory).resolve()
            source = root / 'test.CR3'
            source.touch()
            with unittest.mock.patch('scripts.auto_exposure.read_image', return_value=preview):
                output = cinestill.export_photo(source, output_dir=root, max_size=20)
            self.assertEqual(output, root / 'test_800t.jpg')
            with PIL.Image.open(output) as image:
                self.assertEqual(image.size, (20, 10))
            with self.assertRaisesRegex(ValueError, 'already exists'):
                cinestill.export_photo(source, output_dir=root)
