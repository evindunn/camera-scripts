#!/usr/bin/env python3

"""Export RAW previews with a restrained Tri-X 400-inspired monochrome look.

Contrast +1 means a gentle S-curve with 15% more slope at middle gray,
with smooth shadow and highlight roll-off. This is a stylistic approximation,
not a calibrated film simulation or a camera-specific contrast setting.
No grain, sharpening, or exposure adjustment is added. RAW sensor data is
not developed; the camera's embedded JPEG rendering remains the starting point.
"""

import argparse
import pathlib
import sys

import PIL.Image
import PIL.ImageCms

if __package__:
    import scripts.auto_exposure as auto_exposure
    import scripts.raw_to_jpeg_web as raw_to_jpeg_web
else:
    import auto_exposure
    import raw_to_jpeg_web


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
    """Export a monochrome RAW preview without overwriting existing files.

    :param source: Supported RAW file containing a JPEG preview.
    :param output_dir: Existing destination directory.
    :param max_size: Maximum long edge in pixels, or zero for original size.
    :param quality: JPEG quality from 1 to 100.
    :returns: Absolute output path.
    :raises ValueError: If the source, destination, or settings are invalid.
    :raises OSError: If reading or writing fails.
    """
    source = source.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    if max_size < 0 or not 1 <= quality <= 100:
        raise ValueError('Size must be nonnegative and quality must be between 1 and 100.')
    if not source.is_file() or source.suffix.lower() not in raw_to_jpeg_web.RAW_EXTENSIONS:
        raise ValueError('Source must be an existing supported RAW file.')
    if not output_dir.is_dir():
        raise ValueError('Output directory must already exist.')
    output = output_dir / f'{source.stem}_mono.jpg'
    if output.exists():
        raise ValueError(f'Output already exists: {output}')
    image = monochromize(auto_exposure.read_image(source))
    if max_size:
        image.thumbnail((max_size, max_size), resample=PIL.Image.Resampling.LANCZOS)
    image.info.clear()
    profile = PIL.ImageCms.ImageCmsProfile(PIL.ImageCms.createProfile('sRGB')).tobytes()
    with output.open('xb') as destination:
        image.save(
            destination, format='JPEG', quality=quality, subsampling=0,
            optimize=True, progressive=True, icc_profile=profile,
        )
    return output


def main() -> int:
    """Export RAW files or directories, continuing after individual failures."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sources', nargs='+', type=pathlib.Path, help='RAW files or directories (nonrecursive)')
    parser.add_argument('-o', '--output-dir', type=pathlib.Path, default=pathlib.Path.cwd())
    parser.add_argument('--max-size', type=int, default=3840, help='Maximum long edge (default: 3840; 0: original)')
    parser.add_argument('--quality', type=int, default=95, help='JPEG quality 1–100 (default: 95)')
    args = parser.parse_args()
    if args.max_size < 0 or not 1 <= args.quality <= 100:
        parser.error('--max-size must be nonnegative; --quality must be between 1 and 100')
    failed = False
    for source in args.sources:
        try:
            files = raw_to_jpeg_web.expand_source(source)
        except (OSError, ValueError) as error:
            print(f'Error: {source}: {error}', file=sys.stderr)
            failed = True
            continue
        for file in files:
            try:
                print(export_photo(
                    file, output_dir=args.output_dir, max_size=args.max_size, quality=args.quality,
                ))
            except (OSError, ValueError, PIL.ImageCms.PyCMSError) as error:
                print(f'Error: {file}: {error}', file=sys.stderr)
                failed = True
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
