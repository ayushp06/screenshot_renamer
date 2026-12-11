Screenshot Renamer now names **photos and downloaded images as well as screenshots**.

Save a supported image in a monitored folder and its name changes to a short
description of what it shows. The original filename no longer needs to start
with “Screenshot”.

## What's new

- New setups accept every supported image filename.
- Updating with **Install / repair** removes the old installer's screenshot-only
  restriction. Other custom filename filters are kept.
- Supports PNG, JPEG/JFIF, WebP, GIF, AVIF, BMP, TIFF and ICO. AVIF availability
  depends on the included image codec. SVG and HEIC remain unsupported.
- Photo orientation is corrected only in the preview sent for naming.
- Animated files are named from the first frame; all original frames are kept.
- Browser downloads are picked up when their temporary file gets its final image extension.

Existing images are not scanned or renamed. Only new files saved or moved into
the exact monitored folders are processed. Image bytes, extensions and metadata
are preserved. If naming fails, the original file is left alone.

## Install or update

Download the file for your computer, open it, and click **Install / repair**.
The app installs Python, Ollama and the local model as needed and enables startup.

- Windows: x86_64 for Intel/AMD, arm64 for ARM.
- Mac: arm64 for Apple chips, x86_64 for Intel. Unzip and open the app.
- Linux: x86_64 for Intel/AMD, arm64 for ARM. Allow the file to run as a program.

These downloads are unsigned; Windows and macOS may ask you to approve them.
Mac folder access may also need approval in System Settings. Setup cannot
grant those permissions for you.

Allow 12 GB of free disk space during first setup. 16 GB RAM and a supported GPU
are recommended. Windows 10 22H2+, macOS 14+, and Linux desktops with systemd and
glibc 2.35+ are supported.

All six builds run tests, check the official Ollama download, open the setup
window, and test saved and completed-download images inside the packaged app.
Real GPU performance, permissions and reboot behavior still need checking on
the target computer.

[Setup guide](https://github.com/ayushp06/screenshot_renamer#readme) ·
[Ollama license](https://github.com/ollama/ollama/blob/main/LICENSE) ·
[Gemma terms](https://ai.google.dev/gemma/terms)

SHA256SUMS.txt contains the download checksums. No cloud provider is enabled by setup.
