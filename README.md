# Camera Scripts

Python scripts for photography workflows.

## Setup

Install Python 3.10+ and [Poetry](https://python-poetry.org/docs/#installation).
On macOS, install ExifTool and the Python dependencies:

```sh
brew install exiftool
poetry install
```

Run scripts with `poetry run python scripts/<script>.py`. Use `--help` for options.
Scripts create missing output directories, including parent directories.

## Scripts

- [cinestill_800t.py](scripts/cinestill_800t.py) exports embedded RAW previews with cool shadows, warm highlights, and red halation around bright lights. Saves `<name>_800t.jpg` with the web exporter defaults. Example command `poetry run python scripts/cinestill_800t.py IMG_0001.CR3`.
- [kodak_gold_200.py](scripts/kodak_gold_200.py) exports embedded RAW previews with warm midtones, moderate saturation, and gentle contrast. Saves `<name>_gold.jpg` with the same size and quality defaults as the web exporter. Example command `poetry run python scripts/kodak_gold_200.py IMG_0001.CR3`.
- [tri_x_400.py](scripts/tri_x_400.py): Exports RAW embedded previews with neutral black and white and a gentle contrast +1 S-curve for a restrained Tri-X 400-inspired look, without added grain. Saves `<name>_mono.jpg`; uses the same size and quality defaults as the web exporter. Example: `poetry run python scripts/tri_x_400.py IMG_0001.CR3`.
- [auto_exposure.py](scripts/auto_exposure.py): Automatically adjusts exposure for one or more RAW, JPEG, or PNG files or directories. Saves `<name>_auto.jpg` without overwriting existing files. Uses embedded previews for RAW; limits correction to two stops and protects highlights. Example: `poetry run python scripts/auto_exposure.py IMG_0001.CR3 IMG_0002.JPG -o exports`.
- [exposure_footer.py](scripts/exposure_footer.py): Exports a CR3 preview with shutter speed, ISO, aperture, and focal length on a black footer. Saves `<name>_exposure.jpg` in the current directory.
- [batch_exposure_footer.py](scripts/batch_exposure_footer.py): Adds exposure footers to one or more CR3 files or directories. Directory scans do not include subdirectories.
- [raw_to_jpeg_web.py](scripts/raw_to_jpeg_web.py): Exports embedded RAW previews as JPEGs at quality 95, preserving aspect ratio and scaling down only above a 3840-pixel long edge. Accepts files or directories and saves `<name>_web.jpg` in the current directory.
- [import_to_photos.py](scripts/import_to_photos.py): Imports one or more image paths into the open macOS Photos library with duplicate checking. Use `--dry-run` to list files without importing.
- [review_photos.py](scripts/review_photos.py): Prepares RAW files or directories for review, saving exposure measurements, labeled contact sheets, previews, and a findings template. The repo-local `photography-reviewer` skill reads these artifacts and reviews the photos without a separate API call.
- [generate_review_report.py](scripts/generate_review_report.py): Takes `analysis.json` and completed findings JSON, validates photo coverage, and generates a report with settings, image links, and practice exercises.
- [markdown_to_pdf.py](scripts/markdown_to_pdf.py): Converts a Markdown photo report and its local previews into a printable PDF. Starts each photo section on a new page and keeps the original aspect ratio.
