#!/usr/bin/env python3

"""Prepare a local RAW review bundle for a vision-capable assistant.

Writes analysis.json, labeled contact sheets, oriented JPEG previews, and a
findings.template.json file. The photography-reviewer repository skill inspects
these artifacts and supplies findings to generate_review_report.py. This script
makes no API requests and needs no credentials.
"""

import argparse
import datetime
import json
import pathlib
import sys

import PIL.Image
import PIL.ImageCms
import PIL.ImageDraw
import PIL.ImageFont
import PIL.ImageStat

if __package__:
    import scripts.exposure_footer as exposure_footer
    import scripts.raw_to_jpeg_web as raw_to_jpeg_web
else:
    import exposure_footer
    import raw_to_jpeg_web

METADATA_TAGS = (
    "ExposureCompensation", "ExposureProgram", "ExposureTime", "FNumber", "Flash",
    "FocalLength", "ISO", "LensModel", "Make", "MeteringMode", "Model",
)


def measure_exposure(image: PIL.Image.Image) -> dict:
    """Measure JPEG brightness without assigning an exposure grade.

    :param image: Oriented sRGB preview.
    :returns: Luminance statistics and spatial brightness measurements.
    """
    gray = image.convert("L")
    histogram = gray.histogram()
    count = gray.width * gray.height
    zones = []
    for row in range(3):
        for column in range(3):
            region = gray.crop((
                column * gray.width // 3, row * gray.height // 3,
                (column + 1) * gray.width // 3, (row + 1) * gray.height // 3,
            ))
            zones.append(round(PIL.ImageStat.Stat(region).mean[0], 1))
    return {
        "mean_luminance_0_255": round(PIL.ImageStat.Stat(gray).mean[0], 1),
        "near_black_luminance_le_5_percent": round(sum(histogram[:6]) / count * 100, 2),
        "near_white_luminance_ge_250_percent": round(sum(histogram[250:]) / count * 100, 2),
        "grid_3x3_mean_luminance_row_major": zones,
    }


def prepare_photo(source: pathlib.Path, *, photo_id: str, output_dir: pathlib.Path) -> dict:
    """Extract a small preview and allowlisted metadata for one source.

    :param source: RAW file path.
    :param photo_id: Unique label for matching images and feedback.
    :param output_dir: Review artifact directory.
    :returns: Local analysis record with a relative preview path.
    """
    preview_dir = output_dir / "previews" / photo_id
    preview_dir.mkdir(parents=True)
    preview = raw_to_jpeg_web.export_photo(
        source, output_dir=preview_dir, max_size=1280, quality=85
    )
    metadata = json.loads(exposure_footer.run_exiftool(
        source, "-json", *(f"-{tag}" for tag in METADATA_TAGS)
    ))[0]
    with PIL.Image.open(preview) as image:
        measurements = measure_exposure(image)
        dimensions = list(image.size)
    return {
        "id": photo_id,
        "filename": source.name,
        "settings": {tag: metadata[tag] for tag in METADATA_TAGS if tag in metadata},
        "preview_dimensions": dimensions,
        "measurements": measurements,
        "preview": preview.relative_to(output_dir).as_posix(),
    }


def write_json(path: pathlib.Path, data: dict) -> None:
    """Write a new JSON artifact without replacing an existing file."""
    with path.open("x", encoding="utf-8") as destination:
        json.dump(data, destination, indent=2, ensure_ascii=False)
        destination.write("\n")


def make_contact_sheets(records: list[dict], output_dir: pathlib.Path) -> list[dict]:
    """Create labeled sheets for an overview of every prepared photo.

    :param records: Photo records with IDs and relative preview paths.
    :param output_dir: Bundle directory.
    :returns: Sheet paths and the IDs shown on each sheet.
    """
    sheets = []
    font = PIL.ImageFont.load_default(size=14)
    for start in range(0, len(records), 12):
        group = records[start:start + 12]
        rows = (len(group) + 3) // 4
        sheet = PIL.Image.new("RGB", (1280, rows * 270), "#202020")
        draw = PIL.ImageDraw.Draw(sheet)
        for index, record in enumerate(group):
            x, y = index % 4 * 320, index // 4 * 270
            with PIL.Image.open(output_dir / record["preview"]) as image:
                image.thumbnail((304, 224), resample=PIL.Image.Resampling.LANCZOS)
                sheet.paste(image, (x + (320 - image.width) // 2, y + (224 - image.height) // 2))
            draw.text((x + 8, y + 230), text=record["id"], fill="white", font=font)
            # IDs are authoritative; long filenames may be shortened for the overview.
            draw.text((x + 8, y + 249), text=record["filename"][:35], fill="white", font=font)
        name = f"contact_sheet_{start // 12 + 1:03d}.jpg"
        sheet.save(output_dir / name, format="JPEG", quality=85)
        sheets.append({"path": name, "photo_ids": [record["id"] for record in group]})
    return sheets


def findings_template(records: list[dict]) -> dict:
    """Create an unfilled findings document with one entry per photo."""
    return {
        "schema_version": 1,
        "summary": "",
        "strengths": [],
        "priorities": [],
        "exercises": [{"exercise": "", "success_criteria": ""}],
        "photo_reviews": [
            {"id": record["id"], "what_works": "", "exposure": "",
             "composition": "", "next_shot": ""}
            for record in records
        ],
    }


def main() -> int:
    """Prepare RAW inputs and save model-readable local review artifacts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+", type=pathlib.Path, help="RAW files or directories")
    parser.add_argument("-o", "--output-dir", type=pathlib.Path, help="New bundle directory (default: timestamped in cwd)")
    args = parser.parse_args()
    try:
        files = list(dict.fromkeys(
            file.resolve() for source in args.sources for file in raw_to_jpeg_web.expand_source(source)
        ))
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        output_dir = (
            args.output_dir.expanduser().resolve() if args.output_dir
            else pathlib.Path.cwd() / f"photography_review_{stamp}"
        )
        output_dir.mkdir(parents=True)
        records, errors = [], []
        for index, source in enumerate(files, start=1):
            photo_id = f"photo_{index:04d}"
            print(f"Preparing {photo_id}: {source.name}", file=sys.stderr, flush=True)
            try:
                records.append(prepare_photo(source, photo_id=photo_id, output_dir=output_dir))
            except (OSError, ValueError, PIL.ImageCms.PyCMSError) as error:
                errors.append({"id": photo_id, "filename": source.name, "error": str(error)})
                print(f"Skipping {source.name}: {error}", file=sys.stderr)
        sheets = make_contact_sheets(records, output_dir)
        write_json(output_dir / "analysis.json", {
            "schema_version": 1,
            "notes": {
                "previews": "Oriented, metadata-stripped sRGB camera JPEGs; no Darktable edits or RAW development.",
                "measurements": "JPEG luminance, not RAW clipping or an exposure grade. Grid values run left-to-right, top-to-bottom.",
                "limits": "Resized previews cannot establish critical focus, shake, recoverable highlights, or sensor noise.",
                "paths": "All artifact paths are relative to this analysis.json file.",
            },
            "photos": records, "contact_sheets": sheets, "errors": errors,
        })
        if not records:
            raise ValueError(f"No readable RAW previews. See {output_dir / 'analysis.json'}")
        write_json(output_dir / "findings.template.json", findings_template(records))
        print(output_dir / "analysis.json")
        return int(bool(errors))
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
