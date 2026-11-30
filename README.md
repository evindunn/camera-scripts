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

For AI reviews, set `OPENAI_API_KEY` in your environment or a repo-root `.env` file
to an [OpenAI API key](https://platform.openai.com/api-keys).

## Scripts

- [exposure_footer.py](scripts/exposure_footer.py): Exports a CR3 preview with shutter speed, ISO, aperture, and focal length on a black footer. Saves `<name>_exposure.jpg` in the current directory.
- [batch_exposure_footer.py](scripts/batch_exposure_footer.py): Adds exposure footers to one or more CR3 files or directories. Directory scans do not include subdirectories.
- [raw_to_jpeg_web.py](scripts/raw_to_jpeg_web.py): Exports embedded RAW previews as JPEGs at quality 95, preserving aspect ratio and scaling down only above a 3840-pixel long edge. Accepts files or directories and saves `<name>_web.jpg` in the current directory.
- [import_to_photos.py](scripts/import_to_photos.py): Imports one or more image paths into the open macOS Photos library with duplicate checking. Use `--dry-run` to list files without importing.
- [review_photos.py](scripts/review_photos.py): Reviews RAW files or directories for exposure and composition using resized previews and the OpenAI API, then saves feedback and practice exercises in a new directory. Use `--dry-run` for local analysis without uploads or API charges, or `--model` to select a vision model.
