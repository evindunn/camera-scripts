#!/usr/bin/env python3

"""Export a Canon CR3 preview with exposure settings in a black footer."""

import argparse
import io
import json
import pathlib
import shutil
import subprocess
import sys

import PIL.Image
import PIL.ImageDraw
import PIL.ImageFont
import PIL.ImageOps


def run_exiftool(source: pathlib.Path, *options: str) -> bytes:
    """Read metadata or an embedded image with ExifTool.

    :param source: Absolute path to the source CR3.
    :param options: ExifTool read options.
    :returns: Standard output as bytes.
    :raises ValueError: If ExifTool cannot read the source.
    """
    result = subprocess.run(
        ["exiftool", *options, str(source)], capture_output=True, check=False
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip())
    return result.stdout


def read_settings(source: pathlib.Path) -> tuple[str, int]:
    """Read exposure text and numeric orientation from a CR3.

    :param source: Absolute path to the source CR3.
    :returns: Footer text and EXIF orientation.
    :raises ValueError: If required exposure settings are absent.
    """
    records = json.loads(run_exiftool(
        source, "-json", "-ExposureTime", "-FNumber", "-ISO", "-FocalLength#", "-Orientation#"
    ))
    metadata = records[0]
    required = ("ExposureTime", "ISO", "FNumber", "FocalLength")
    missing = [tag for tag in required if metadata.get(tag) is None]
    if missing:
        raise ValueError(f"Missing exposure metadata: {', '.join(missing)}")
    text = (
        f"{metadata['ExposureTime']} s   |   ISO {metadata['ISO']}"
        f"   |   f/{metadata['FNumber']}"
        f"   |   {float(metadata['FocalLength']):g} mm"
    )
    return text, int(metadata.get("Orientation", 1))


def read_preview(source: pathlib.Path, orientation: int) -> PIL.Image.Image:
    """Extract and orient the largest available embedded JPEG.

    :param source: Absolute path to the source RAW file.
    :param orientation: Source orientation used if the preview has none.
    :returns: An oriented RGB image with its color profile, if present.
    :raises ValueError: If no supported preview exists.
    """
    for tag in ("JpgFromRaw", "PreviewImage"):
        data = run_exiftool(source, "-b", f"-{tag}")
        if not data:
            continue
        with PIL.Image.open(io.BytesIO(data)) as image:
            exif = image.getexif()
            if 274 not in exif:
                exif[274] = orientation
                image.info["exif"] = exif.tobytes()
            return PIL.ImageOps.exif_transpose(image).convert("RGB")
    raise ValueError("The RAW file has no JpgFromRaw or PreviewImage JPEG.")


def add_footer(image: PIL.Image.Image, text: str) -> PIL.Image.Image:
    """Append a black bar with centered white exposure text.

    :param image: Oriented photo.
    :param text: Exposure settings to draw.
    :returns: Photo with an added footer, without cropping.
    """
    padding = max(8, round(image.width * 0.025))
    size = max(1, round(image.width * 0.025))
    font = PIL.ImageFont.load_default(size=size)
    while font.getlength(text) > image.width - 2 * padding and size > 1:
        size -= 1
        font = PIL.ImageFont.load_default(size=size)
    left, top, right, bottom = font.getbbox(text)
    height = bottom - top + 2 * padding
    result = PIL.Image.new("RGB", (image.width, image.height + height), "black")
    result.paste(image, (0, 0))
    draw = PIL.ImageDraw.Draw(result)
    draw.text(
        ((image.width - (right - left)) / 2 - left, image.height + padding - top),
        text=text, fill="white", font=font,
    )
    return result


def export_photo(source: pathlib.Path, output: pathlib.Path | None = None) -> pathlib.Path:
    """Export one CR3 with an exposure footer.

    :param source: Source Canon CR3 file.
    :param output: Optional JPEG destination; defaults to the working directory.
    :returns: Absolute path to the exported JPEG.
    :raises OSError: If a file cannot be read or written.
    :raises ValueError: If input or metadata is invalid, or output exists.
    """
    source = source.expanduser().resolve()
    output = (
        output.expanduser().resolve() if output is not None
        else pathlib.Path.cwd() / f"{source.stem}_exposure.jpg"
    )
    if source.suffix.lower() != ".cr3" or not source.is_file():
        raise ValueError("Source must be an existing .CR3 file.")
    if output.suffix.lower() not in (".jpg", ".jpeg"):
        raise ValueError("Output must have a .jpg or .jpeg extension.")
    if output.exists():
        raise ValueError(f"Output already exists: {output}")
    if not shutil.which("exiftool"):
        raise ValueError("ExifTool is required. On macOS: brew install exiftool")
    text, orientation = read_settings(source)
    image = read_preview(source, orientation)
    result = add_footer(image, text)
    options = {"icc_profile": image.info["icc_profile"]} if image.info.get("icc_profile") else {}
    # Exclusive creation prevents replacement of an existing photo.
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as destination:
        result.save(destination, format="JPEG", quality=95, subsampling=0, **options)
    return output


def main() -> int:
    """Parse command options and export an annotated JPEG."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path, help="Source Canon CR3 file")
    parser.add_argument("-o", "--output", type=pathlib.Path, help="Output .jpg path")
    args = parser.parse_args()
    try:
        output = export_photo(args.source, args.output)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
