#!/usr/bin/env python3

"""Export RAW previews with a Kodak Gold 200-inspired color look.

The preset adds moderate saturation, warmth in the midtones and upper
midtones, and a gentle contrast curve. It starts from the embedded JPEG
and is a stylistic approximation with no added grain or sharpening.
"""

import pathlib
import sys

import PIL.Image
import PIL.ImageEnhance

if __package__:
    import scripts.film_preview as film_preview
else:
    import film_preview


def colorize(image: PIL.Image.Image) -> PIL.Image.Image:
    """Apply warm color and gentle contrast to an sRGB photo.

    :param image: Oriented RGB image converted to sRGB.
    :returns: RGB image with the Gold 200-inspired color treatment.
    """
    table = []
    for warmth in (0.025, 0.007, -0.035):
        for value in range(256):
            tone = value / 255
            contrast = tone + 0.2 * tone * (1 - tone) * (2 * tone - 1)
            # Peak the warmth at two-thirds and taper it to zero at both ends.
            weight = 6.75 * tone * tone * (1 - tone)
            table.append(round(255 * (contrast + warmth * weight)))
    saturated = PIL.ImageEnhance.Color(image).enhance(1.10)
    return saturated.point(table)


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
        suffix='_gold', render=colorize,
    )


def main() -> int:
    """Run the Gold 200 preview exporter."""
    return film_preview.run_cli(__doc__, export=export_photo)


if __name__ == '__main__':
    sys.exit(main())
