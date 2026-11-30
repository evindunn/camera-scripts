#!/usr/bin/env python3

"""Import image files into the currently open macOS Photos library."""

import argparse
import pathlib
import subprocess
import sys

APPLESCRIPT = """
on run paths
    set imageFiles to {}
    repeat with imagePath in paths
        set end of imageFiles to POSIX file (contents of imagePath) as alias
    end repeat
    tell application "Photos"
        set importedPhotos to import imageFiles skip check duplicates false
        return count of importedPhotos
    end tell
end run
"""


def main() -> int:
    """Validate files and import them with duplicate checking enabled."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "sources", nargs="+", type=pathlib.Path,
        help="Image files to import",
    )
    parser.add_argument("--dry-run", action="store_true", help="List files without importing")
    args = parser.parse_args()
    files = list(dict.fromkeys(source.expanduser().resolve() for source in args.sources))
    for file in files:
        if not file.is_file():
            parser.error(f"Not an existing file: {file}")
    if args.dry_run:
        for file in files:
            print(file)
        return 0
    if sys.platform != "darwin":
        parser.error("Importing requires macOS and Photos.")
    # Pass paths as arguments so filenames never become AppleScript code.
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-", *(str(file) for file in files)],
            input=APPLESCRIPT, text=True, capture_output=True, check=False,
        )
    except OSError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    if result.returncode:
        print(f"Photos import failed: {result.stderr.strip()}", file=sys.stderr)
        return 1
    print(f"Imported {result.stdout.strip()} photo(s) into Photos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
