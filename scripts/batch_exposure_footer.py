#!/usr/bin/env python3

"""Export one or more CR3 previews with exposure footers."""

import argparse
import pathlib
import sys

if __package__:
    import scripts.exposure_footer as exposure_footer
else:
    import exposure_footer


def expand_source(source: pathlib.Path) -> list[pathlib.Path]:
    """Expand a directory into its CR3 files in filename order.

    :param source: A CR3 file or directory, with optional user-home shorthand.
    :returns: The source file or immediate CR3 children of a directory.
    :raises OSError: If the directory cannot be read.
    :raises ValueError: If a directory contains no CR3 files.
    """
    source = source.expanduser()
    if not source.is_dir():
        return [source]
    files = sorted(
        (path for path in source.iterdir() if path.suffix.lower() == ".cr3" and path.is_file()),
        key=str,
    )
    if not files:
        raise ValueError("Directory contains no CR3 files.")
    return files


def main() -> int:
    """Process all source paths and return failure if any export fails."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "sources", nargs="+", type=pathlib.Path, help="Source Canon CR3 files or directories"
    )
    args = parser.parse_args()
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
                output = exposure_footer.export_photo(file)
            except (OSError, ValueError) as error:
                print(f"Error: {file}: {error}", file=sys.stderr)
                failed = True
            else:
                print(output)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
