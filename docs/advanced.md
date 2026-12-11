# Screenshot Renamer

Keep your OS screenshot shortcut. This Python 3.11+ CLI watches explicitly chosen
folders and renames newly saved images using Ollama vision. Existing files are
not renamed. Clipboard-only captures are outside this version's scope.

A capture might become
`2026-12-10_aersp-313-orbital-plane-change-diagram.png`.
The date is your local date at first observation, not inference completion.
The original extension and image bytes are preserved.

## Install and try manually

Clone this repo, then on Linux/macOS:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
cp config.example.toml config.toml
# Edit config.toml: use your confirmed absolute screenshot directory.
.venv/bin/screenshot-renamer --config "/absolute/path/config.toml" doctor
.venv/bin/screenshot-renamer --config "/absolute/path/config.toml" rename-one "/absolute/path/sample.png" --dry-run
.venv/bin/screenshot-renamer --config "/absolute/path/config.toml" watch --dry-run
```

On Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
Copy-Item config.example.toml config.toml
# Edit config.toml before continuing.
.\.venv\Scripts\screenshot-renamer.exe --config "C:\absolute\config.toml" doctor
.\.venv\Scripts\screenshot-renamer.exe --config "C:\absolute\config.toml" rename-one "C:\absolute\sample.png" --dry-run
.\.venv\Scripts\screenshot-renamer.exe --config "C:\absolute\config.toml" watch --dry-run
```

Save a new test screenshot with your usual shortcut while the dry-run watcher is
running. It prints only the proposed basename and changes nothing. Ctrl+C stops
it. Dry-run still sends a resized image to the configured provider, including the
cloud provider if explicitly opted in. Preview names can reveal visible content;
do not redirect dry-run output to shared logs.

When satisfied, use `watch` without `--dry-run`. `rename-one PATH` always previews
unless you supply `--apply`; `--apply` and `--dry-run` are mutually exclusive.
All commands require `--config` **before** the subcommand.

## Confirm the screenshot folder first

Choose the exact folders whose new images you want renamed. Avoid watching
your whole home directory. Pictures and Downloads can be selected explicitly,
but all new supported images in those folders will then be renamed. The CLI
does not choose folders automatically or watch subdirectories.

- **Linux:** use your desktop's screenshot UI/preferences to inspect its save
  location. GNOME, KDE, custom shortcuts and tools such as Flameshot can differ.
  Take a capture with the normal shortcut and confirm the actual saved file.
- **Windows:** Win+PrtScn commonly saves to a Screenshots subfolder of Pictures.
  Snipping Tool and OneDrive settings can change the location or saving behavior.
  Open the saved capture in Explorer and copy its actual folder path.
- **macOS:** open the screenshot toolbar with Shift+Command+5 and inspect
  Options → Save to. Confirm with a saved capture in Finder. A clipboard
  destination must be changed to a disk destination for this app to see it.

Use TOML literal strings for Windows paths, e.g.
`directories = ['C:\Users\you\OneDrive\Pictures\Screenshots']`,
or forward slashes. Configure multiple absolute folders in the array.
`patterns = []` accepts all supported extensions; glob filters such as
`["Screenshot*.png", "Screen Shot*.png"]` are case-sensitive and apply to basenames.
Adjust filters to your desktop's language and capture tool.

### Opt in to common save locations

To cover the usual save locations without recursive monitoring, explicitly list
Pictures, Desktop, Downloads, Documents and your desktop's screenshot subfolder.
For example (replace the paths with your own existing absolute folders):

```toml
directories = [
  "/absolute/path/Pictures",
  "/absolute/path/Desktop",
  "/absolute/path/Downloads",
  "/absolute/path/Documents",
  "/absolute/path/Pictures/Screenshots",
]
patterns = []
```

This configuration monitors only the listed folders, not their subdirectories
or the entire computer. All new supported images are accepted, regardless of
filename. Add other exact save directories as needed.

To restrict naming, set optional basename globs, for example
`patterns = ["Screenshot*.png"]` for screenshots or
`patterns = ["photo-*.jpg"]` for selected photos. Set `patterns = []` to accept
all supported filenames. Installer upgrades remove the old installer's exact
screenshot-only preset while preserving other custom filters.

Supported extensions are `.png`, `.jpg`, `.jpeg`, `.jpe`, `.jfif`, `.webp`,
`.gif`, `.avif`, `.bmp`, `.tif`, `.tiff` and `.ico`. AVIF needs a Pillow build
with its AVIF codec. Unsupported formats, including SVG and HEIC, stay unchanged.
Only a decoded preview is rotated according to EXIF orientation and resized;
the original file, metadata and any animation frames remain byte-identical.

## Ollama and OCR

Download and install [Ollama for your OS](https://ollama.com/download), following
the [official quickstart](https://docs.ollama.com/quickstart).
Open the Ollama application or run `ollama serve` if a server is not already
running. Pull a **local vision-capable** model, for example:

```sh
ollama pull gemma3:4b
ollama list
curl http://127.0.0.1:11434/api/tags
```

Set `model` to the exact installed name and `endpoint` to the Ollama server base
URL. Model memory requirements vary; choose a vision model your machine can run.
The app uses Ollama's [image chat API](https://docs.ollama.com/capabilities/vision)
and [installed-model listing](https://docs.ollama.com/api/tags). Doctor checks
connectivity and installed name; it does not prove vision support. Test an actual
image with `rename-one --dry-run` to check that.

Optional OCR: install Tesseract separately with your OS package manager or a
trusted installer, ensure `tesseract --version` works, then set `ocr = true`.
No Python OCR dependency is required. Missing or failed Tesseract produces a
generic warning and vision still runs. OCR uses the resized copy and default
installed language; extracted text is bounded and never logged.

### Linux installation without sudo or startup services

You can extract the official Linux package under your own account. On x86-64:

```sh
mkdir -p "$HOME/.local/share/ollama-runtime" "$HOME/.local/bin"
curl -fL --retry 3 -o "$HOME/.local/share/ollama-runtime/package.tar.zst" https://ollama.com/download/ollama-linux-amd64.tar.zst
tar --zstd -xf "$HOME/.local/share/ollama-runtime/package.tar.zst" -C "$HOME/.local/share/ollama-runtime"
ln -s "$HOME/.local/share/ollama-runtime/bin/ollama" "$HOME/.local/bin/ollama"
```

This needs `zstd` and does not register a system service. Keep the extracted
`bin` and `lib` folders together. Start a local-only server in one terminal:

```sh
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 OLLAMA_CONTEXT_LENGTH=4096 "$HOME/.local/bin/ollama" serve
```

In another terminal, pull the model and run the app's manual checks above.
Each naming request unloads its model when done, freeing model GPU/RAM between
captures. This trades a model reload on the next capture for lower idle usage.
The watcher waits on filesystem events and a blocking work queue; it does not
repeatedly scan directories. Inference uses one worker and at most 64 output tokens.
The 4096-token context limits memory usage for this short naming task.
Stopping or rebooting the computer stops this manually started server; run the
same server command again before using the renamer. This does not enable
either Ollama or the screenshot watcher at sign-in.

## Optional cloud provider

There is no automatic fallback. To use an OpenAI-compatible image Chat
Completions endpoint, explicitly set:

```toml
provider = "openai"
cloud_opt_in = true
endpoint = "https://api.openai.com/v1"
model = "YOUR_VISION_MODEL"
api_key_env = "OPENAI_API_KEY"
```

Set that environment variable in the **background process's** environment;
do not put the key in TOML, command arguments, startup templates, or Git.
This sends the resized screenshot and optional OCR text to the configured service.
Provider compatibility, cost and retention are your service's responsibility.
Ollama defaults to loopback; configuring a remote Ollama endpoint sends data
there. Use local model names, not Ollama cloud-backed models, for local processing.

## Background startup (only after manual dry-run verification)

These templates are **not installed by the app**. Replace every placeholder with
an absolute executable/config path; an activated venv and interactive shell are
never needed. Keep the venv in a permanent location and recreate startup entries
if it moves. Do not run multiple watchers on the same folders.

Background jobs may start before Ollama. Inference failures leave captures
unchanged and are not retried automatically. Start Ollama at sign-in too if
needed. Run `doctor` as the same user with the same executable, config and
environment as the job. Check loopback connectivity, model installation, folder
permissions, firewall rules and service logs if manual execution works but the
job fails. Shell environment exports do not necessarily reach startup jobs.

### Linux: systemd user service

Copy `startup/screenshot-renamer.service` to
`~/.config/systemd/user/screenshot-renamer.service` (create the directory first).
Edit its two absolute paths. systemd interprets percent signs as specifiers;
escape a literal percent in paths as `%%`. Then:

```sh
systemctl --user daemon-reload
systemctl --user enable --now screenshot-renamer.service
systemctl --user status screenshot-renamer.service
journalctl --user -u screenshot-renamer.service -f
```

This runs as your user, not root. Removal:

```sh
systemctl --user disable --now screenshot-renamer.service
rm ~/.config/systemd/user/screenshot-renamer.service
systemctl --user daemon-reload
```

### Linux: start Ollama automatically, including before login

Copy `startup/ollama.service` to `~/.config/systemd/user/ollama.service` and
replace its executable placeholder with an absolute path. The template binds
only to localhost, disables Ollama cloud features, uses a 4096-token context,
allows one loaded model/parallel request, and unloads idle models immediately.
Stop any manually started `ollama serve` first so the port is free.

```sh
systemctl --user daemon-reload
systemctl --user enable --now ollama.service
loginctl enable-linger "$USER"
systemctl --user is-active ollama.service screenshot-renamer.service
systemctl --user is-enabled ollama.service screenshot-renamer.service
```

Linger starts your user services at boot and keeps them running after logout.
It may require administrator authorization depending on the system. An encrypted
home that is unavailable until login can prevent pre-login startup. Both
services resume normal operation after wake; a sleeping or powered-off computer
cannot process captures. Neither service preloads the vision model.

Check logs with `journalctl --user -u ollama.service`. To remove Ollama startup:

```sh
systemctl --user disable --now ollama.service
rm ~/.config/systemd/user/ollama.service
systemctl --user daemon-reload
```

If you enabled linger only for this app and no longer need any user services
after logout, undo it with `loginctl disable-linger "$USER"`.

### Windows: Task Scheduler at user sign-in

In PowerShell, from this repo:

```powershell
.\startup\register-task.ps1 -Executable "C:\absolute\.venv\Scripts\screenshot-renamer.exe" -Config "C:\absolute\config.toml"
Start-ScheduledTask -TaskName ScreenshotRenamer
Get-ScheduledTaskInfo -TaskName ScreenshotRenamer
```

The script registers a limited, interactive task for the current user, allows
battery operation, and disables Task Scheduler's execution time limit. It does
not start the task immediately. Use Task Scheduler History and Last Run Result
to diagnose startup; run the same command in a terminal for application logs.
If local script execution is restricted, review the script and use your
organization's approved PowerShell policy. Removal:

```powershell
.\startup\remove-task.ps1
```

### macOS: per-user LaunchAgent

Copy `startup/com.screenshot-renamer.plist` to
`~/Library/LaunchAgents/com.screenshot-renamer.plist`.
Replace the executable, config and both log paths with absolute paths (no `~`).
XML-escape special characters such as `&` in paths. Then:

```sh
plutil -lint ~/Library/LaunchAgents/com.screenshot-renamer.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.screenshot-renamer.plist
launchctl print gui/$(id -u)/com.screenshot-renamer
```

Read the configured stderr log. macOS may require Files and Folders permissions
for the background executable to access the chosen screenshot directory.
Removal:

```sh
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.screenshot-renamer.plist
rm ~/Library/LaunchAgents/com.screenshot-renamer.plist
```

## File safety and limits

- Only create/move events after watcher start are accepted. Existing images and
  modification-only events are ignored. Duplicate events are coalesced.
- A single worker drains a bounded queue; a full queue drops new work with a
  generic warning and leaves the file intact. Failed work is not auto-retried.
- Size, modification time and identity must stay stable for `settle_seconds`,
  and Pillow must decode the file before inference. A second identity check
  rejects changes during inference. No filesystem watcher can prove that a
  writer will never resume after a long pause; increase the settle interval for
  slow or network-synced captures. Use local screenshot folders where possible.
- Resizing occurs only in memory. Model output is treated as data; paths,
  traversal, control characters, empty and Windows device names are rejected.
  Remaining punctuation becomes hyphens; stems use ASCII and a 100-character cap.
  Conservative component and Windows legacy path budgets apply on every OS.
- Collisions use `-2`, `-3`, etc., with an exclusive operation. Windows uses
  no-replace rename. POSIX uses atomic exclusive hard-link creation followed by
  source unlink. If hard links are unsupported (e.g. some mounted filesystems),
  the original remains. There is no unsafe overwrite fallback.
- POSIX link/unlink is not a single atomic move: a crash or unlink failure may
  leave both names pointing to the same bytes. The app retains both rather than
  risking data loss. Do not have another program edit/replace captures while
  they are being renamed. Symlinks and non-regular files are rejected.
- Own destinations are suppressed before the operation; recent identities are
  cached with a bounded 4096-entry limit. Very delayed duplicate events after
  cache eviction can be processed again.
- Ordinary logs contain status and exception types, never filenames, images,
  OCR text, provider responses or keys. Explicit preview output contains names.
  Visible instructions are marked untrusted in prompts, and responses must
  pass filename validation; model descriptions can still be inaccurate.

## Verified local Ollama setup

The app was verified with Ollama 0.40.21 and `gemma3:4b` on Linux with an
RTX 4060 Laptop GPU (8 GB VRAM), using a 4096-token context. A generated MATLAB
error image produced `orbit-index-out-of-bounds`. Dry-run preserved the source,
and the live watcher made exactly one inference and one byte-identical rename
in a temporary folder. The first cold request took about 58 seconds.

The earlier `llama3.2-vision:11b` example failed to load on this Ollama release
with `unknown model architecture: mllama`; the default and examples now use the
verified Gemma model. This is a configuration choice, not an automatic fallback.

The Linux systemd user services were also verified live in the five opted-in
common save folders above: one generated image in each folder was renamed with
identical bytes, while an ordinary image basename was ignored in the earlier screenshot-only version. Synthetic test
images were removed afterward. Both services were active and enabled, with user
lingering enabled for boot startup and operation after logout. A real reboot
was not performed.

With the model unloaded, the Ollama and watcher processes used approximately
79 MiB of resident RAM combined and accumulated no CPU ticks in a five-second
idle sample. Inference temporarily uses GPU memory; model unloading was verified
through Ollama's API. These are observations on the test laptop, not guarantees
for other systems or workloads.

## Tests

```sh
python -m pip install -e '.[test]'
python -m pytest -q
```

Tests use a fake vision provider: no Ollama, Tesseract, API keys or real screenshot
folders are needed. They include a live watchdog integration test for exactly
one rename with identical bytes, collisions including a racing destination,
partial writes, duplicate events, filtering, dry-run and provider failure.
GitHub Actions runs on Ubuntu, Windows and macOS with Python 3.11 and 3.14.
Startup templates still require manual verification on each target machine.
