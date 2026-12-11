Download the file for your computer, open it, and click **Install / repair**.

This release includes a setup window, bundled Python, automatic Ollama and
Gemma 3 4B downloads, a check that image naming works, and automatic startup.
You can choose folders during setup and stop background startup from the same window.

**Downloads**
- Windows: choose x86_64 for Intel/AMD, or arm64 for ARM.
- Mac: choose arm64 for Apple chips, or x86_64 for Intel. Unzip and open the app.
- Linux: choose x86_64 for Intel/AMD, or arm64 for ARM. Allow the file to run as a program.

Setup needs internet access, at least 12 GB of free disk space, and time to download
several gigabytes. 16 GB RAM and a supported GPU are recommended.
Windows 10 22H2+, macOS 14+, and Linux desktops with systemd and glibc 2.35+ are supported.

**Before installing**
- These apps are unsigned. Windows or macOS may ask you to approve them.
- On a Mac, folder access may need approval in System Settings.
- Only the folders you choose are watched, without subfolders.
- Only new images with screenshot-style filenames are picked up.
- Windows and Mac startup runs at sign-in. Linux also attempts startup before sign-in.
- Python is included; Ollama and model weights download during setup.

Every download is built on its own operating system and processor.
The build runs automated tests and an offline rename test inside the packaged app.
Real GPU use, permissions, security prompts and reboot behavior need checking
on the computer where it is installed.

The app runs locally and unloads the model after each naming request.
Original image bytes are preserved. No cloud provider is enabled by setup.

[Setup guide](https://github.com/ayushp06/screenshot_renamer#readme) ·
[Ollama license](https://github.com/ollama/ollama/blob/main/LICENSE) ·
[Gemma terms](https://ai.google.dev/gemma/terms)

SHA256SUMS.txt contains the download checksums.

Repair also downloads the model named in your saved settings if you changed it.
