# camera-scripts

This repo contains scripts for working with images shot on my digital camera, which right now is a Canon 250D.

## general guidance
- Make [scripts](./scripts/) executable after generating them
- Keep [README.md](./README.md) limited to dependency setup and a short script list.
- Use Poetry with package mode disabled; scripts run directly without installing this repo as a package.
- Manage dependencies with `poetry add` and commit `poetry.lock` when dependencies change.
- Reuse the ExifTool extraction helpers in [exposure_footer.py](./scripts/exposure_footer.py). RAW exports use embedded JPEG previews, not sensor development or Darktable edits.
- Preserve source files and refuse to overwrite existing outputs. Default exports go in the current working directory.
- Preserve aspect ratio and never enlarge web exports. Defaults are JPEG quality 95, 4:4:4, and a 3840-pixel maximum long edge.
- Keep Photos imports explicit: require one or more paths, retain duplicate checking, and pass filenames as arguments rather than interpolating AppleScript.
- For photography reviews, use the repo-local [photography-reviewer skill](./.agents/skills/photography-reviewer/SKILL.md): prepare a bundle, inspect its images and analysis, write findings, then generate the report.
- Keep reviewer extraction and report rendering deterministic. The active model supplies the critique; scripts do not call a separate API or load credentials. JPEG brightness statistics cannot establish RAW clipping or exposure quality by themselves.
