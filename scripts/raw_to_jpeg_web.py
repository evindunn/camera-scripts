#!/usr/bin/env python3

"""Export RAW embedded previews as high-quality, web-sized JPEGs."""

import argparse
import io
import json
import pathlib
import shutil
import sys

import PIL.Image
import PIL.ImageCms

if __package__:
    import scripts.exposure_footer as exposure_footer
else:
    import exposure_footer

RAW_EXTENSIONS = frozenset({
    ".3fr", ".arw", ".cr2", ".cr3", ".crw", ".dng", ".erf", ".iiq",
    ".kdc", ".mef", ".mos", ".mrw", ".nef", ".nrw", ".orf", ".pef",
    ".raf", ".raw", ".rw2", ".rwl", ".sr2", ".srf", ".srw", ".x3f",
})


def expand_source(source: pathlib.Path) -> list[pathlib.Path]:
    """Find immediate RAW files in a directory or return a single source.

    :param source: RAW file or directory path.
    :returns: Files in filename order; subdirectories are not searched.
    :raises ValueError: If a directory has no supported RAW files.
    """
    source = source.expanduser()
    if not source.is_dir():
        return [source]
    files = sorted(
        (path for path in source.iterdir() if path.suffix.lower() in RAW_EXTENSIONS and path.is_file()),
        key=str,
    )
    if not files:
        raise ValueError("Directory contains no supported RAW files.")
    return files


def export_photo(
    source: pathlib.Path, *, output_dir: pathlib.Path, max_size: int = 3840, quality: int = 95
) -> pathlib.Path:
    """Export an oriented preview as an optimized progressive sRGB JPEG.

    :param source: RAW file with an embedded JPEG preview.
    :param output_dir: Existing destination directory.
    :param max_size: Maximum long edge in pixels, or zero for original size.
    :param quality: JPEG quality from 1 to 100.
    :returns: Absolute output path.
    :raises ValueError: If settings or source are invalid, or output exists.
    :raises OSError: If extraction, color conversion, or output fails.
    """
    if max_size < 0 or not 1 <= quality <= 100:
        raise ValueError("Size must be nonnegative and quality must be between 1 and 100.")
    source = source.expanduser().resolve()
    if source.suffix.lower() not in RAW_EXTENSIONS or not source.is_file():
        raise ValueError("Source must be an existing supported RAW file.")
    output_dir = output_dir.expanduser().resolve()
    if not output_dir.is_dir():
        raise ValueError("Output directory must already exist.")
    output = output_dir / f"{source.stem}_web.jpg"
    if output.exists():
        raise ValueError(f"Output already exists: {output}")
    if not shutil.which("exiftool"):
        raise ValueError("ExifTool is required. On macOS: brew install exiftool")
    metadata = json.loads(exposure_footer.run_exiftool(source, "-json", "-Orientation#"))[0]
    image = exposure_footer.read_preview(source, int(metadata.get("Orientation", 1)))
    srgb = PIL.ImageCms.ImageCmsProfile(PIL.ImageCms.createProfile("sRGB"))
    profile = image.info.get("icc_profile")
    if profile:
        image = PIL.ImageCms.profileToProfile(
            image, inputProfile=PIL.ImageCms.ImageCmsProfile(io.BytesIO(profile)),
            outputProfile=srgb, outputMode="RGB",
        )
    if max_size:
        image.thumbnail((max_size, max_size), resample=PIL.Image.Resampling.LANCZOS)
    # Strip source metadata, including location and any stale orientation tags.
    image.info.clear()
    with output.open("xb") as destination:
        image.save(
            destination, format="JPEG", quality=quality, subsampling=0,
            optimize=True, progressive=True, icc_profile=srgb.tobytes(),
        )
    return output


def main() -> int:
    """Export files and directory contents, continuing after individual failures."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+", type=pathlib.Path, help="RAW files or directories")
    parser.add_argument("-o", "--output-dir", type=pathlib.Path, default=pathlib.Path.cwd())
    parser.add_argument("--max-size", type=int, default=3840, help="Long edge in pixels (default: 3840; 0: original)")
    parser.add_argument("--quality", type=int, default=95, help="JPEG quality 1–100 (default: 95)")
    args = parser.parse_args()
    if args.max_size < 0 or not 1 <= args.quality <= 100:
        parser.error("--max-size must be nonnegative; --quality must be between 1 and 100")
    failed = False
    for source in args.sources:
        try:
            files = expand_source(source)
        except (OSError, ValueError) as error:
            print(f"Error: {source}: {error}", file=sys.stderr)
            failed = True
            continue
        for file in files:
            try:
                output = export_photo(
                    file, output_dir=args.output_dir, max_size=args.max_size, quality=args.quality
                )
            except (OSError, ValueError, PIL.ImageCms.PyCMSError) as error:
                print(f"Error: {file}: {error}", file=sys.stderr)
                failed = True
            else:
                print(output)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
