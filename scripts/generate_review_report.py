#!/usr/bin/env python3

"""Validate model-written findings and render a local photography review report.

Usage: generate_review_report.py path/to/analysis.json path/to/findings.json
The findings format is provided in each bundle's findings.template.json.
No model calls are made. Output defaults to review.md beside analysis.json.
"""

import argparse
import json
import os.path
import pathlib
import sys
import urllib.parse


def require_text(value: object, label: str) -> str:
    """Require a nonempty string for a named findings field."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must contain nonempty text.")
    return value.strip()


def require_text_list(value: object, label: str) -> None:
    """Require a nonempty list of nonempty strings."""
    if not isinstance(value, list) or not value:
        raise ValueError(f"{label} must contain at least one entry.")
    for entry in value:
        require_text(entry, label)


def validate_findings(analysis: dict, findings: dict) -> dict[str, dict]:
    """Check schema versions, photo coverage, and required review content.

    :param analysis: Prepared review bundle manifest.
    :param findings: Assistant-authored observations and recommendations.
    :returns: Validated reviews indexed by photo ID.
    :raises ValueError: If findings are incomplete or refer to unknown photos.
    """
    if analysis.get("schema_version") != 1 or findings.get("schema_version") != 1:
        raise ValueError("Both documents must use schema_version 1.")
    photos = analysis.get("photos")
    if not isinstance(photos, list) or not photos:
        raise ValueError("Analysis must contain at least one photo.")
    expected = set()
    for photo in photos:
        if not isinstance(photo, dict):
            raise ValueError("Each analysis photo must be an object.")
        photo_id = require_text(photo.get("id"), "Photo ID")
        require_text(photo.get("filename"), "Photo filename")
        require_text(photo.get("preview"), "Photo preview")
        if photo_id in expected:
            raise ValueError(f"Duplicate analysis photo ID: {photo_id}")
        expected.add(photo_id)
    require_text(findings.get("summary"), "Summary")
    for field in ("strengths", "priorities"):
        require_text_list(findings.get(field), field)
    exercises = findings.get("exercises")
    if not isinstance(exercises, list) or not exercises:
        raise ValueError("Include at least one exercise.")
    for exercise in exercises:
        if not isinstance(exercise, dict):
            raise ValueError("Each exercise must be an object.")
        require_text(exercise.get("exercise"), "Exercise")
        require_text(exercise.get("success_criteria"), "Exercise success criteria")
    entries = findings.get("photo_reviews")
    if not isinstance(entries, list):
        raise ValueError("photo_reviews must be a list.")
    reviews = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Each photo review must be an object.")
        photo_id = require_text(entry.get("id"), "Review ID")
        if photo_id not in expected or photo_id in reviews:
            raise ValueError(f"Unknown or duplicate review ID: {photo_id}")
        for field in ("what_works", "exposure", "composition", "next_shot"):
            require_text(entry.get(field), f"{photo_id}.{field}")
        reviews[photo_id] = entry
    missing = expected - reviews.keys()
    if missing:
        raise ValueError(f"Missing photo reviews: {', '.join(sorted(missing))}")
    return reviews


def render_report(analysis: dict, findings: dict, *, bundle_dir: pathlib.Path, output: pathlib.Path) -> str:
    """Render validated findings with exposure metadata and relative image links.

    :param analysis: Prepared review manifest.
    :param findings: Model-authored findings in template format.
    :param bundle_dir: Location of the manifest and preview images.
    :param output: Destination used to calculate relative image links.
    :returns: Complete Markdown report.
    :raises ValueError: If findings or preview paths are invalid.
    """
    reviews = validate_findings(analysis, findings)
    lines = ["# Photography review", "", findings["summary"].strip(), ""]
    for title, field in (("Strengths", "strengths"), ("Priorities", "priorities")):
        lines.extend([f"## {title}", ""])
        lines.extend(f"- {text.strip()}" for text in findings[field])
        lines.append("")
    lines.extend(["## Next-shoot exercises", ""])
    for index, exercise in enumerate(findings["exercises"], start=1):
        lines.append(f"{index}. {exercise['exercise'].strip()} Success: {exercise['success_criteria'].strip()}")
    for photo in analysis["photos"]:
        review = reviews[photo["id"]]
        preview = (bundle_dir / photo["preview"]).resolve()
        if not preview.is_relative_to(bundle_dir.resolve()) or not preview.is_file():
            raise ValueError(f"Missing preview or path outside bundle: {photo['preview']}")
        link = urllib.parse.quote(pathlib.Path(os.path.relpath(preview, output.parent.resolve())).as_posix())
        filename = photo["filename"].replace("\n", " ").replace("`", "")
        lines.extend(["", f"## {photo['id']} — {filename}", "", f"![{photo['id']}]({link})", ""])
        settings = photo.get("settings", {})
        if settings:
            lines.extend(["**Recorded settings:** " + "; ".join(
                f"{tag}: {value}" for tag, value in settings.items()
            ), ""])
        for title, field in (
            ("What works", "what_works"), ("Exposure", "exposure"),
            ("Composition", "composition"), ("Try next", "next_shot"),
        ):
            lines.extend([f"**{title}:** {review[field].strip()}", ""])
    if analysis.get("errors"):
        lines.extend(["## Files not reviewed", ""])
        for error in analysis["errors"]:
            lines.append(f"- {error['filename']}: {error['error']}")
        lines.append("")
    lines.extend([
        "## Review limits", "",
        "Based on resized camera JPEG previews. Brightness measurements do not establish RAW clipping, "
        "recoverable detail, critical focus, shake, or sensor noise.", "",
    ])
    return "\n".join(lines)


def main() -> int:
    """Read analysis and findings files and write a new report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=pathlib.Path, help="Bundle analysis.json")
    parser.add_argument("findings", type=pathlib.Path, help="Completed findings JSON")
    parser.add_argument("-o", "--output", type=pathlib.Path, help="New report path (default: bundle/review.md)")
    args = parser.parse_args()
    try:
        manifest = args.analysis.expanduser().resolve()
        output = args.output.expanduser().resolve() if args.output else manifest.parent / "review.md"
        analysis = json.loads(manifest.read_text(encoding="utf-8"))
        findings = json.loads(args.findings.expanduser().read_text(encoding="utf-8"))
        if not isinstance(analysis, dict) or not isinstance(findings, dict):
            raise ValueError("Analysis and findings must be JSON objects.")
        text = render_report(analysis, findings, bundle_dir=manifest.parent, output=output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as destination:
            destination.write(text)
        print(output)
        return 0
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
