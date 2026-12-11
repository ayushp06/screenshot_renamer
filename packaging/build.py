"""Build a self-contained download on its target operating system."""
import argparse
import importlib.metadata
from pathlib import Path
import platform
import shutil
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument("--label", required=True)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
licenses = root / "build/licenses"
licenses.mkdir(parents=True, exist_ok=True)
shutil.copy2(root / "packaging/PYTHON-LICENSE.txt", licenses / "PYTHON-LICENSE.txt")
shutil.copy2(root / "packaging/THIRD_PARTY.md", licenses / "THIRD_PARTY.md")
for name in ("pillow", "watchdog", "zstandard", "certifi"):
    distribution = importlib.metadata.distribution(name)
    for file in distribution.files or []:
        if any(part.lower().startswith(("license", "copying", "notice")) for part in file.parts):
            path = Path(distribution.locate_file(file))
            if path.is_file():
                shutil.copy2(path, licenses / (name + "_" + str(file).replace("/", "_").replace("\\", "_")))
command = [
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
    "--name", "ScreenshotRenamer", "--specpath", "build",
    "--collect-submodules", "watchdog.observers",
    "--add-data", str(licenses) + ":licenses",
]
if sys.platform in ("win32", "darwin"):
    command.append("--windowed")
command.append(str(root / "packaging/entry.py"))
subprocess.run(command, cwd=root, check=True)
release = root / "release"
release.mkdir(exist_ok=True)
if sys.platform == "darwin":
    binary = root / "dist/ScreenshotRenamer.app/Contents/MacOS/ScreenshotRenamer"
    output = release / f"screenshot-renamer-{args.label}.zip"
    subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
                    str(root / "dist/ScreenshotRenamer.app"), str(output)], check=True)
else:
    binary = root / ("dist/ScreenshotRenamer.exe" if sys.platform == "win32" else "dist/ScreenshotRenamer")
    suffix = ".exe" if sys.platform == "win32" else ".run"
    output = release / f"screenshot-renamer-{args.label}{suffix}"
    shutil.copy2(binary, output)
subprocess.run([str(binary), "--self-test"], check=True, timeout=45)
subprocess.run([str(binary), "--help"], check=True, timeout=15)
gui = [str(binary), "--self-test-gui"]
if sys.platform == "linux" and not __import__("os").environ.get("DISPLAY"):
    gui = ["xvfb-run", "-a", *gui]
subprocess.run(gui, check=True, timeout=30)
print(f"Built and checked {output.name} ({output.stat().st_size / 1024**2:.1f} MiB)")
