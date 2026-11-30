# Camera Scripts

A collection of Python scripts for photography workflows.

## Setup

Install Python 3.10 or newer and Poetry, then install the project dependencies:

```sh
poetry install
```

This project uses Poetry with package mode disabled. Scripts run directly and
are not installed as a Python package.

## Add exposure settings to a CR3 photo

Install [ExifTool](https://exiftool.org/) separately. On macOS:

```sh
brew install exiftool
```

Export the embedded JPEG with shutter speed, ISO, aperture, and focal length in white text
on a black footer:

```sh
poetry run python scripts/exposure_footer.py '/path/to/photo.CR3'
```

The default output is `photo_exposure.jpg` in the current working directory.
To choose a destination:

```sh
poetry run python scripts/exposure_footer.py '/path/to/photo.CR3' -o '/path/to/output.jpg'
```

The footer is added below the photo without cropping. The source is unchanged,
and existing output files are never overwritten. Text looks like
`1/250 s | ISO 100 | f/2.8 | 50 mm`.

The script uses the CR3's embedded `JpgFromRaw` JPEG, falling back to
`PreviewImage`. Preview size and quality depend on the camera. It does not
develop RAW sensor data. It applies the image orientation and retains the
preview's ICC color profile when available. Other source metadata is not copied.
Files without a supported preview or all four settings produce an error.

## Process multiple CR3 photos

Pass one or more file or directory paths to the batch script:

```sh
poetry run python scripts/batch_exposure_footer.py '/path/to/first.CR3' '/path/to/second.CR3'
```

For a directory, all immediate CR3 files are processed in filename order.
Extensions are case-insensitive. Subdirectories are not searched. You can mix
files and directories in the same command:

```sh
poetry run python scripts/batch_exposure_footer.py '/path/to/photos' '/path/to/extra.CR3'
```

Directories with no CR3 files produce an error; processing continues.

Shell globs also work:

```sh
poetry run python scripts/batch_exposure_footer.py /path/to/photos/*.CR3
```

Each JPEG is saved in the current working directory as `<name>_exposure.jpg`. The batch continues
after a file fails and exits with status 1 if any export fails. Existing outputs
are never overwritten.
Sources with the same filename produce the same output name; later exports
report an error rather than replace the existing output.

## Export RAW photos for the web

```sh
poetry run python scripts/raw_to_jpeg_web.py '/path/to/photo.CR3' '/path/to/photos'
```

Exports `<name>_web.jpg` in the current working directory, without a footer.
Defaults favor high quality: JPEG quality 95, full color detail (4:4:4), and a
3840-pixel maximum long edge. Aspect ratio is preserved and images are never
enlarged. JPEGs are optimized and progressive, with an embedded sRGB profile.
Existing ICC profiles are converted to sRGB; untagged previews are assumed sRGB.
Source metadata, including GPS, is removed.

```sh
poetry run python scripts/raw_to_jpeg_web.py '/path/to/photo.CR3' --max-size 2560 --quality 95
poetry run python scripts/raw_to_jpeg_web.py '/path/to/photos' --max-size 0 -o '/existing/output/dir'
```

Accepts common RAW extensions such as CR3, CR2, NEF, ARW, RAF, RW2, and DNG.
Files must contain an ExifTool-readable `JpgFromRaw` or `PreviewImage` JPEG.
This exports the camera's embedded rendering; it does not develop RAW sensor
data or apply Darktable edits. Preview resolution depends on the source.
Directories are scanned without recursion, with case-insensitive extensions.
Failures are reported while other files continue; any failure gives exit status 1.
Existing outputs are never overwritten, including collisions between source names.

## Import exports into Apple Photos

On macOS, supply one or more image paths. Shell globs work:

```sh
poetry run python scripts/import_to_photos.py ./*_web.jpg
```

Or name specific image files:

```sh
poetry run python scripts/import_to_photos.py '/path/to/first.jpg' '/path/to/second.jpg'
```

Use `--dry-run` to list files without importing. Imports go into the currently
open Photos library, with duplicate checking enabled. Photos may prompt about
duplicates, and macOS may ask you to allow your terminal to control Photos.
The script uses the built-in `osascript` command and needs no extra dependencies.

## Add dependencies

```sh
poetry add package-name
```

Commit `poetry.lock` when dependencies change so environments stay consistent.
