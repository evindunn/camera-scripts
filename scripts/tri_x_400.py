#!/usr/bin/env python3

"""Export RAW previews with a restrained Tri-X 400-inspired monochrome look.

Contrast +1 means a gentle S-curve with 15% more slope at middle gray,
with smooth shadow and highlight roll-off. This is a stylistic approximation,
not a calibrated film simulation or a camera-specific contrast setting.
No grain, sharpening, or exposure adjustment is added. RAW sensor data is
not developed; the camera's embedded JPEG rendering remains the starting point.
"""

import pathlib
import sys

import PIL.Image

if __package__:
    import scripts.film_preview as film_preview
else:
    import film_preview


def monochromize(image: PIL.Image.Image) -> PIL.Image.Image:
    """Apply neutral monochrome and contrast +1 to an sRGB photo.

    :param image: Oriented RGB image converted to sRGB.
    :returns: Neutral RGB image with smooth contrast and intact tonal endpoints.
    """
    # Blend the identity curve with smoothstep: mid-gray slope is 1.15.
    table = []
    for value in range(256):
        tone = value / 255
        curved = 0.7 * tone + 0.3 * tone * tone * (3 - 2 * tone)
        table.append(round(255 * curved))
    return image.convert('L').point(table).convert('RGB')


def export_photo(
    source: pathlib.Path, *, output_dir: pathlib.Path, max_size: int = 3840, quality: int = 95
) -> pathlib.Path:
    """Export a styled RAW preview without overwriting existing files.

    :param source: Supported RAW file containing a JPEG preview.
    :param output_dir: Destination directory, created with missing parents.
    :param max_size: Maximum long edge in pixels, or zero for original size.
    :param quality: JPEG quality from 1 to 100.
    :returns: Absolute output path.
    :raises ValueError: If the source, destination, or settings are invalid.
    :raises OSError: If reading or writing fails.
    """
    return film_preview.export_photo(
        source, output_dir=output_dir, max_size=max_size, quality=quality,
        suffix='_mono', render=monochromize,
    )


def main() -> int:
    """Run the Tri-X 400 preview exporter."""
    return film_preview.run_cli(__doc__, export=export_photo)


if __name__ == '__main__':
    sys.exit(main())
