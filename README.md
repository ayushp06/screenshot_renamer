# Screenshot Renamer

Save an image and get a useful filename. Screenshot Renamer names new photos,
downloads and screenshots based on what they show. Keep using your normal
screenshot shortcut and your usual browser.

For example:

`download-18372.jpg` → `2026-12-11_sunset-over-snowy-mountains.jpg`

It still names screenshots too: `2026-12-11_matlab-index-out-of-bounds.png`.

It runs on your computer. Your images are not sent to a cloud service.

## Download

[Get the latest release](https://github.com/ayushp06/screenshot_renamer/releases/latest).

Choose the file for your computer:

| Computer | Download |
| --- | --- |
| Windows, Intel or AMD processor | [Windows installer](https://github.com/ayushp06/screenshot_renamer/releases/latest/download/screenshot-renamer-windows-x86_64.exe) |
| Windows, ARM processor | [Windows ARM installer](https://github.com/ayushp06/screenshot_renamer/releases/latest/download/screenshot-renamer-windows-arm64.exe) |
| Mac with an Apple chip, such as M1 or M2 | [Mac installer](https://github.com/ayushp06/screenshot_renamer/releases/latest/download/screenshot-renamer-macos-arm64.zip) |
| Mac with an Intel processor | [Intel Mac installer](https://github.com/ayushp06/screenshot_renamer/releases/latest/download/screenshot-renamer-macos-x86_64.zip) |
| Linux, Intel or AMD processor | [Linux installer](https://github.com/ayushp06/screenshot_renamer/releases/latest/download/screenshot-renamer-linux-x86_64.run) |
| Linux, ARM processor | [Linux ARM installer](https://github.com/ayushp06/screenshot_renamer/releases/latest/download/screenshot-renamer-linux-arm64.run) |

You do not need Python, a paid account, or an API key.

Use Windows 10 22H2 or newer, macOS 14 or newer, or a Linux desktop with systemd.
The Linux downloads need glibc 2.35 or newer; Ubuntu 22.04 and newer work.
Allow at least **12 GB of free disk space** during setup. **16 GB of RAM is
recommended**. A supported graphics card makes naming faster.

## Set it up

1. **Open the download.** On a Mac, unzip it and open ScreenshotRenamer.
   On Linux, open the file's Properties and allow it to run as a program first.
2. **Check the folder list.** Setup suggests Pictures, Desktop, Downloads,
   Documents and the usual Screenshots folder. You can remove folders or add
   the exact folder where you save images.
3. **Click Install / repair.** Leave the window open while setup downloads Ollama
   and the vision model. The first setup downloads several gigabytes and may
   take a few minutes.
4. Wait for **“Setup is complete.”** You can then close the window.

Setup installs the app in your account, downloads the local naming model, checks
that it can read an image, and turns on automatic startup. There is nothing to
start manually afterward. Windows and Mac start the app when you sign in.
Linux also tries to keep it running before sign-in and after logout.

These downloads are not signed with a paid Windows or Apple certificate.
Your computer may ask you to approve them. Only use downloads from this
repository's release page. On a Mac, you may need to approve the app under
**System Settings → Privacy & Security** and allow access to the selected folders.
Setup cannot grant those permissions for you.

## Try it

Download a photo or take a screenshot and save it in one of the listed folders.
After a short wait, its name should change. The original filename does not
matter: `photo.jpg`, `IMG_1234.png` and `download.webp` are all picked up.

Supported files: **PNG, JPEG (including JFIF), WebP, GIF, AVIF, BMP, TIFF and ICO**.
AVIF support can vary by platform. SVG and HEIC files are not supported and are
left alone.

Only new files saved or moved into the listed folders are renamed. Existing
images, files in unlisted subfolders, and images kept only on the clipboard
are left alone. Incomplete browser downloads are ignored until they finish and
receive their final image extension.

Only the listed folders are watched. If you save images somewhere else, open
setup again and add that exact folder.

### Updating from a screenshot-only version

Download the new installer and click **Install / repair**. It removes the old
installer's screenshot-only restriction, so newly saved photos and downloads
work too. Filename filters you added yourself are kept; see the
[advanced guide](docs/advanced.md) if you want to remove those.

## Change folders, update, or stop it

Open the installer again.

- Change the folder list and click **Install / repair** to save it.
- Download and run a newer release to update the app.
- Click **Stop background startup** to stop the app and prevent it from starting
  again. Your images, settings and downloaded model are kept.

The app doesn't run while the computer is asleep or turned off. It resumes
when the computer is awake and the startup job is running.

## What happens to my images?

For animations and multi-page images, naming uses the first frame or page.
The complete original file is kept.

The original image stays in the same folder. Only its filename changes; its
image bytes are preserved. If a name is already taken, the app adds `-2`,
`-3`, and so on. If naming fails, the original is kept.

The app uses a smaller copy of the image for naming. Model memory is released
after each image, so it does not keep several gigabytes of GPU memory occupied
while idle. Loading the model again adds a short delay to the next image.
Computers without a supported GPU can take considerably longer.

## If something goes wrong

Run setup again and click **Install / repair**. Check that you have enough free
space and an internet connection for the initial downloads.

If images are not being renamed, check the folder list and supported file types.
If you added filename filters, those still apply. On macOS, also check the app's folder access in System Settings.

Settings and logs are stored here:

| System | App folder |
| --- | --- |
| Windows | `%LOCALAPPDATA%\ScreenshotRenamer` |
| macOS | `~/Library/Application Support/ScreenshotRenamer` |
| Linux | `~/.local/share/screenshot-renamer` |

The `logs` folder contains setup and background logs. Do not post private
screenshots or API keys when reporting a problem.

## More information

- [Manual setup, command-line use and optional OCR/cloud settings](docs/advanced.md)
- [Build the downloads or run the tests](docs/building.md)
- [Included software and its licenses](packaging/THIRD_PARTY.md)
- [Ollama license](https://github.com/ollama/ollama/blob/main/LICENSE)
- [Gemma model terms](https://ai.google.dev/gemma/terms)

The installer downloads Ollama and Gemma separately. Their licenses and terms
apply to those downloads. There is no subscription or cloud fallback.

Release checks cover all six operating-system/processor builds, including an
offline image-save-and-rename test in each built app. Real GPU performance,
security prompts, folder permissions and restart-after-reboot behavior still
need checking on the target computer.
