"""Shared RAW preview export for film-inspired presets."""

import argparse
import collections.abc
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


def export_photo(
    source: pathlib.Path, *, output_dir: pathlib.Path, max_size: int, quality: int,
    suffix: str, render: collections.abc.Callable[[PIL.Image.Image], PIL.Image.Image],
) -> pathlib.Path:
    """Export a styled RAW preview without overwriting existing files.

    :param source: Supported RAW file containing a JPEG preview.
    :param output_dir: Destination directory, created with missing parents.
    :param max_size: Maximum long edge in pixels, or zero for original size.
    :param quality: JPEG quality from 1 to 100.
    :param suffix: Filename suffix before the JPEG extension.
    :param render: Transform that takes and returns an RGB image.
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
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f'{source.stem}{suffix}.jpg'
    if output.exists():
        raise ValueError(f'Output already exists: {output}')
    image = render(auto_exposure.read_image(source))
    if max_size:
        image.thumbnail((max_size, max_size), resample=PIL.Image.Resampling.LANCZOS)
    image.info.clear()
    profile = PIL.ImageCms.ImageCmsProfile(PIL.ImageCms.createProfile('sRGB')).tobytes()
    destination = output.open('xb')
    try:
        with destination:
            image.save(
                destination, format='JPEG', quality=quality, subsampling=0,
                optimize=True, progressive=True, icc_profile=profile,
            )
    except (OSError, ValueError):
        output.unlink()
        raise
    return output


def run_cli(description: str, *, export: collections.abc.Callable[..., pathlib.Path]) -> int:
    """Export RAW files or directories, continuing after individual failures.

    :param description: Command help text.
    :param export: Function that exports one source with the requested settings.
    :returns: Exit status, nonzero if any source failed.
    """
    parser = argparse.ArgumentParser(description=description)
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
                print(export(
                    file, output_dir=args.output_dir, max_size=args.max_size, quality=args.quality,
                ))
            except (OSError, ValueError, PIL.ImageCms.PyCMSError) as error:
                print(f'Error: {file}: {error}', file=sys.stderr)
                failed = True
    return int(failed)
