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
- Keep reviewer measurements deterministic and prompts concise. Send resized, metadata-stripped previews and allowlisted exposure metadata; JPEG brightness statistics cannot establish RAW clipping or exposure quality by themselves.
- The reviewer uses the OpenAI Responses API through the standard library. Keep credentials in `OPENAI_API_KEY`, retain offline dry runs, and mock paid requests in tests.
