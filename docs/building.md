# Build and test

You only need these steps if you want to work on the code. Normal users should
download a release instead.

## Run the tests

Use Python 3.11 or newer:

```sh
python -m venv .venv
# Activate the environment using your operating system's usual command.
python -m pip install -e ".[test,bundle]"
python -m pytest -q
```

The tests use fake vision responses. They do not need Ollama, a model, an API key
or access to real screenshot folders.

## Build a standalone download

Build on the operating system and processor you want to support:

```sh
python packaging/build.py --label linux-x86_64
```

Use the matching label: `linux-x86_64`, `linux-arm64`, `windows-x86_64`,
`windows-arm64`, `macos-x86_64` or `macos-arm64`.
The output goes into `release/`. Python is included in the download.
The build also runs the packaged app's offline self-test.

The installer uses a separate local Ollama server at `127.0.0.1:11435`.
It does not change an Ollama service used by another app. Its model files use
Ollama's usual user model folder, so existing downloaded models can be reused.
The manual CLI setup in the advanced guide uses port 11434 instead.

Ollama 0.40.21 downloads are pinned to the official release's SHA-256 checksums.
Update the version and checksums together in `installer.py` when changing it.
Ollama's GPU support still depends on the computer's hardware and drivers;
the installer does not replace graphics drivers.

## Publish a release

Update the version in `pyproject.toml` and the notes in `RELEASE_NOTES.md`.
Commit the changes, create a version tag such as `v0.3.0`, and push it.
GitHub Actions builds and tests all six downloads plus a Python wheel and source
package. It publishes the release only if every build passes.

`SHA256SUMS.txt` lists the checksums of the published files. The GitHub Actions
run records the source commit used for the build.

Windows and macOS downloads are currently unsigned. Signing and notarization
require the maintainer's own certificates. The build does not disable or bypass
operating-system security checks.

## v0.3.0 live check

On Linux, the running service renamed generated house images saved as JPEG,
completed from a browser-style temporary WebP download, and moved in as GIF.
The names described the house, the original bytes and extensions were preserved,
and no image was renamed again. Test images were removed afterward. Existing
personal images were not used for the check.
