#!/usr/bin/env python3

"""Export embedded RAW previews with a CineStill 800T-inspired look.

This stylistic approximation adds cool shadows, warm highlights, and red
halation around bright lights. It preserves the preview's starting white
balance and adds no grain or sharpening.
"""

import pathlib
import sys

import PIL.Image
import PIL.ImageChops
import PIL.ImageFilter

if __package__:
    import scripts.film_preview as film_preview
else:
    import film_preview


def colorize(image: PIL.Image.Image) -> PIL.Image.Image:
    """Apply split toning and red halation to an sRGB preview.

    :param image: Oriented RGB image converted to sRGB.
    :returns: Styled RGB image at the original dimensions.
    """
    table = []
    for shadow, highlight in ((-0.065, 0.045), (0.015, 0), (0.085, -0.045)):
        for value in range(256):
            tone = value / 255
            weight = tone * (1 - tone)
            contrast = tone + 0.25 * weight * (2 * tone - 1)
            shift = shadow * (1 - tone) + highlight * tone
            table.append(round(255 * (contrast + 4 * weight * shift)))
    styled = image.point(table)

    # Subtract the light source so uniform bright areas stay neutral white.
    lights = image.convert('L').point([max(0, value - 215) * 2 for value in range(256)])
    radius = max(1.0, max(image.size) / 400)
    glow = PIL.ImageChops.subtract(lights.filter(PIL.ImageFilter.GaussianBlur(radius)), lights)
    red, green, blue = styled.split()
    return PIL.Image.merge('RGB', (PIL.ImageChops.screen(red, glow), green, blue))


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
        suffix='_800t', render=colorize,
    )


def main() -> int:
    """Run the CineStill 800T preview exporter."""
    return film_preview.run_cli(__doc__, export=export_photo)


if __name__ == '__main__':
    sys.exit(main())
