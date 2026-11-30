"""Check printable report pagination, image embedding, and source preservation."""

import pathlib
import re
import tempfile
import unittest

import PIL.Image

import scripts.markdown_to_pdf as pdf


class MarkdownPdfTests(unittest.TestCase):
    """Validate the Markdown-to-PDF file contract."""

    def test_photo_sections_embed_images_and_start_new_pages(self):
        """Render two image sections with distinct pages and retain all inputs."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            for name, size, color in (("wide.jpg", (600, 400), "red"), ("tall.jpg", (400, 600), "blue")):
                PIL.Image.new("RGB", size, color).save(root / name)
            source = root / "review.md"
            text = (
                "# Review\n\n## photo_0001\n\n![Wide](wide.jpg)\n\n"
                "**Exposure:** f/8 & ISO 100.\n\n## photo_0002\n\n![Tall](tall.jpg)\n\n"
                "1. Try a *cleaner* background.\n"
            )
            source.write_text(text)
            output = root / "review.pdf"
            pdf.render_pdf(source, output)
            data = output.read_bytes()
            self.assertTrue(data.startswith(b"%PDF-"))
            self.assertEqual(len(re.findall(rb"/Type /Page\b", data)), 2)
            self.assertEqual(data.count(b"/Subtype /Image"), 2)
            self.assertEqual(source.read_text(), text)
            self.assertTrue((root / "wide.jpg").is_file())
            original = output.read_bytes()
            with self.assertRaises(FileExistsError):
                pdf.render_pdf(source, output)
            self.assertEqual(output.read_bytes(), original)

    def test_remote_image_fails_without_creating_partial_pdf(self):
        """Reject remote preview links without downloading or leaving output."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            source = root / "review.md"
            source.write_text("## Photo\n\n![Remote](https://example.com/photo.jpg)\n")
            output = root / "review.pdf"
            with self.assertRaisesRegex(ValueError, "local image"):
                pdf.render_pdf(source, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
