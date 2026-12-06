#!/usr/bin/env python3

"""Batch-correct exposure in JPEG/PNG photos or embedded RAW previews.

Targets middle gray at the median brightness, limits changes to two stops,
and limits brightening to protect the brightest 0.5% of channel samples.
This scene-blind estimate can change intentionally dark or bright scenes.
RAW sensor data is not developed. Outputs omit source metadata.
"""

import argparse
import io
import json
import math
import pathlib
import shutil
import sys

import PIL.Image
import PIL.ImageCms
import PIL.ImageOps

if __package__:
    import scripts.exposure_footer as exposure_footer
    import scripts.raw_to_jpeg_web as raw_to_jpeg_web
else:
    import exposure_footer
    import raw_to_jpeg_web

IMAGE_EXTENSIONS = frozenset({'.jpg', '.jpeg', '.png'})
SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | raw_to_jpeg_web.RAW_EXTENSIONS


def linear_value(value: int) -> float:
    """Decode an eight-bit sRGB channel into linear light."""
    channel = value / 255
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def percentile(histogram: list[int], fraction: float) -> int:
    """Return the channel value at a histogram percentile."""
    target = max(1, math.ceil(sum(histogram) * fraction))
    count = 0
    for value, frequency in enumerate(histogram):
        count += frequency
        if count >= target:
            return value
    return 0


def correct_exposure(image: PIL.Image.Image) -> tuple[PIL.Image.Image, float]:
    """Estimate and apply a bounded linear-light exposure gain.

    :param image: RGB image in sRGB color space.
    :returns: Corrected image and applied exposure change in stops.
    """
    sample = image.copy()
    sample.thumbnail((1024, 1024))
    median = linear_value(percentile(sample.convert('L').histogram(), 0.5))
    if median == 0:
        return image.copy(), 0.0
    gain = max(0.25, min(4.0, 0.18 / median))
    channels = sample.histogram()
    combined = [sum(channels[index::256]) for index in range(256)]
    highlight = linear_value(percentile(combined, 0.995))
    if gain > 1 and highlight:
        gain = min(gain, max(1.0, 0.98 / highlight))
    table = []
    for value in range(256):
        light = min(1.0, linear_value(value) * gain)
        encoded = 12.92 * light if light <= 0.0031308 else 1.055 * light ** (1 / 2.4) - 0.055
        table.append(round(encoded * 255))
    return image.point(table * 3), math.log2(gain)


def read_image(source: pathlib.Path) -> PIL.Image.Image:
    """Read an oriented RGB photo and convert its embedded profile to sRGB.

    :param source: Supported photo file.
    :returns: Oriented sRGB image.
    :raises ValueError: If RAW extraction needs an unavailable ExifTool.
    """
    if source.suffix.lower() in raw_to_jpeg_web.RAW_EXTENSIONS:
        if not shutil.which('exiftool'):
            raise ValueError('ExifTool is required for RAW files: brew install exiftool')
        metadata = json.loads(exposure_footer.run_exiftool(source, '-json', '-Orientation#'))[0]
        image = exposure_footer.read_preview(source, int(metadata.get('Orientation', 1)))
    else:
        with PIL.Image.open(source) as opened:
            if 'A' in opened.getbands() or 'transparency' in opened.info:
                raise ValueError('Transparent images are not supported for JPEG export.')
            image = PIL.ImageOps.exif_transpose(opened).convert('RGB')
    profile = image.info.get('icc_profile')
    if profile:
        image = PIL.ImageCms.profileToProfile(
            image, inputProfile=PIL.ImageCms.ImageCmsProfile(io.BytesIO(profile)),
            outputProfile=PIL.ImageCms.createProfile('sRGB'), outputMode='RGB',
        )
    return image


def export_photo(source: pathlib.Path, *, output_dir: pathlib.Path, max_size: int, quality: int) -> tuple[pathlib.Path, float]:
    """Save a corrected JPEG without replacing a source or existing output.

    :param source: Input photo path.
    :param output_dir: Existing output directory.
    :param max_size: Maximum long edge, or zero to retain original dimensions.
    :param quality: JPEG quality from 1 to 100.
    :returns: Output path and exposure adjustment in stops.
    :raises ValueError: If input, output, or export settings are invalid.
    """
    source = source.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    if max_size < 0 or not 1 <= quality <= 100:
        raise ValueError('Invalid size or JPEG quality.')
    if not source.is_file() or source.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError('Source must be a supported RAW, JPEG, or PNG file.')
    if not output_dir.is_dir():
        raise ValueError('Output directory must already exist.')
    output = output_dir / f'{source.stem}_auto.jpg'
    if output.exists():
        raise ValueError(f'Output already exists: {output}')
    image, stops = correct_exposure(read_image(source))
    if max_size:
        image.thumbnail((max_size, max_size), resample=PIL.Image.Resampling.LANCZOS)
    image.info.clear()
    profile = PIL.ImageCms.ImageCmsProfile(PIL.ImageCms.createProfile('sRGB')).tobytes()
    with output.open('xb') as destination:
        image.save(destination, format='JPEG', quality=quality, subsampling=0,
                   optimize=True, progressive=True, icc_profile=profile)
    return output, stops


def main() -> int:
    """Correct all supplied photos and continue after individual failures."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sources', nargs='+', type=pathlib.Path, help='Photos or directories (nonrecursive)')
    parser.add_argument('-o', '--output-dir', type=pathlib.Path, default=pathlib.Path.cwd())
    parser.add_argument('--max-size', type=int, default=3840, help='Maximum long edge (0: original size)')
    parser.add_argument('--quality', type=int, default=95, help='JPEG quality (default: 95)')
    args = parser.parse_args()
    if args.max_size < 0 or not 1 <= args.quality <= 100:
        parser.error('--max-size must be nonnegative; --quality must be between 1 and 100')
    failed = False
    seen = set()
    for source in args.sources:
        try:
            source = source.expanduser()
            files = sorted(path for path in source.iterdir() if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS) if source.is_dir() else [source]
            if not files:
                raise ValueError('Directory contains no supported photos.')
        except (OSError, ValueError) as error:
            print(f'Error: {source}: {error}', file=sys.stderr)
            failed = True
            continue
        for file in files:
            if file.resolve() in seen:
                continue
            seen.add(file.resolve())
            try:
                output, stops = export_photo(file, output_dir=args.output_dir, max_size=args.max_size, quality=args.quality)
                print(f'{output} ({stops:+.2f} stops)')
            except (OSError, ValueError, PIL.ImageCms.PyCMSError) as error:
                print(f'Error: {file}: {error}', file=sys.stderr)
                failed = True
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
