"""Per-user setup for the standalone release downloads."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import platform
import plistlib
from queue import Queue, Empty
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from threading import Thread
import time
from urllib.request import urlopen
import zipfile

from .config import load
from .providers import HTTPVision, request_json
from .core import sanitize

OLLAMA_VERSION = "0.40.21"
MODEL = "gemma3:4b"
ENDPOINT = "http://127.0.0.1:11435"
LEGACY_SCREENSHOT_PATTERNS = ["Screenshot*", "Screen Shot*", "screenshot*", "screen-shot*", "ScreenShot*"]
ASSETS = {
    "ollama-linux-amd64.tar.zst": "cd138f8e33433ad7d5c227859e7dc04f6333e69fb1ad1729da5d972602064d7b",
    "ollama-linux-arm64.tar.zst": "3c1ea88ea926ff2996ded5d2062a4fca3cccde198b2b3997603b10d121a8be67",
    "ollama-windows-amd64.zip": "fa72024c5efea1161a595d09838e045f2a100feb8ab0c01f4d5b3c9d92c64130",
    "ollama-windows-arm64.zip": "6cd6e85c7a18a6d18bd16e0396bb920c8edadbdeda35b8cb021b8c4eb05a5d66",
    "ollama-darwin.tgz": "f6eb3742fafa6ed9bfe337ddcb8047a4fc369bb75f4eb4097761624e19c012ac",
}


def app_dir():
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "ScreenshotRenamer"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/ScreenshotRenamer"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "screenshot-renamer"


def executable(root):
    return root / ("screenshot-renamer.exe" if sys.platform == "win32" else "screenshot-renamer")


def asset_name():
    machine = platform.machine().lower()
    if machine not in ("x86_64", "amd64", "arm64", "aarch64"):
        raise RuntimeError("This processor is not supported by this release.")
    arch = "arm64" if machine in ("arm64", "aarch64") else "amd64"
    if sys.platform == "darwin":
        return "ollama-darwin.tgz"
    if sys.platform == "win32":
        return f"ollama-windows-{arch}.zip"
    if sys.platform == "linux":
        return f"ollama-linux-{arch}.tar.zst"
    raise RuntimeError("Setup supports Windows, macOS and Linux desktops with systemd.")


def runtime_executable(root):
    folder = root / f"ollama-{OLLAMA_VERSION}"
    if sys.platform == "win32":
        return folder / "ollama.exe"
    return folder / ("ollama" if sys.platform == "darwin" else "bin/ollama")


def common_folders():
    home = Path.home()
    folders = {name: home / name for name in ("Pictures", "Desktop", "Downloads", "Documents")}
    if sys.platform == "linux" and shutil.which("xdg-user-dir"):
        for name, key in (("Pictures", "PICTURES"), ("Desktop", "DESKTOP"),
                          ("Downloads", "DOWNLOAD"), ("Documents", "DOCUMENTS")):
            value = subprocess.run(["xdg-user-dir", key], capture_output=True, text=True, check=True).stdout.strip()
            if value:
                folders[name] = Path(value)
    elif sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            for name, value in (("Pictures", "My Pictures"), ("Desktop", "Desktop"),
                                ("Documents", "Personal"),
                                ("Downloads", "{374DE290-123F-4565-9164-39C4925E467B}")):
                try:
                    folders[name] = Path(os.path.expandvars(winreg.QueryValueEx(key, value)[0]))
                except FileNotFoundError:
                    pass
    result = [p.resolve() for p in folders.values() if p.is_dir() and p.resolve() != home.resolve()]
    if folders["Pictures"].is_absolute() and folders["Pictures"].resolve() != home.resolve():
        result.append(folders["Pictures"] / "Screenshots")
    if sys.platform == "darwin":
        saved = subprocess.run(["defaults", "read", "com.apple.screencapture", "location"],
                               capture_output=True, text=True)
        if saved.returncode == 0:
            location = Path(saved.stdout.strip()).expanduser()
            if location.is_absolute() and location != home:
                result.append(location)
    return list(dict.fromkeys(result))


def validate_folders(folders):
    if not folders:
        raise ValueError("Choose at least one image save folder.")
    result = []
    for value in folders:
        path = Path(value).expanduser()
        if not path.is_absolute() or path.resolve() in (Path.home().resolve(), Path(path.anchor)):
            raise ValueError("Choose specific save folders, not a whole drive or home folder.")
        if path.exists() and not path.is_dir():
            raise ValueError("One of the chosen paths is not a folder.")
        result.append(path.resolve())
    return list(dict.fromkeys(result))


def write_config(root, folders):
    import dataclasses
    path = root / "config.toml"
    if path.exists():
        config = load(path)
        if config.provider != "ollama" or config.endpoint != ENDPOINT:
            raise ValueError("Existing settings use a different provider. They have been left unchanged.")
        data = dataclasses.asdict(config)
        data.pop("directories")
        if config.patterns == LEGACY_SCREENSHOT_PATTERNS:
            data["patterns"] = []
    else:
        data = {"patterns": [], "provider": "ollama", "model": MODEL,
                "endpoint": ENDPOINT, "ocr": False}
    data = {"directories": [str(p) for p in folders], **data}
    temporary = path.with_suffix(".toml.new")
    with temporary.open("w", encoding="utf-8") as file:
        file.write("\n".join(f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in data.items()) + "\n")
    temporary.chmod(0o600)
    temporary.replace(path)


def download(url, target, expected, report):
    import ssl
    import certifi
    digest = sha256()
    received, last_percent = 0, -10
    with urlopen(url, timeout=60, context=ssl.create_default_context(cafile=certifi.where())) as response:
        total = int(response.headers.get("Content-Length", 0))
        with target.open("xb") as output:
            while chunk := response.read(1024 * 1024):
                received += len(chunk)
                if received > 4 * 1024**3:
                    raise ValueError("The Ollama download is larger than expected.")
                digest.update(chunk)
                output.write(chunk)
                percent = int(received * 100 / total) if total else 0
                if percent >= last_percent + 10:
                    report(f"Downloading Ollama: {percent}%")
                    last_percent = percent
    if digest.hexdigest() != expected:
        target.unlink()
        raise ValueError("The Ollama download failed its security check. Please try again.")


def extract_archive(archive, target):
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as bundle:
            total = 0
            for member in bundle.infolist():
                path = PurePosixPath(member.filename)
                total += member.file_size
                if (path.is_absolute() or ".." in path.parts or "\\" in member.filename
                        or "\\" in member.orig_filename or ":" in member.filename or total > 32 * 1024**3
                        or stat.S_ISLNK(member.external_attr >> 16)):
                    raise ValueError("Unsafe path in the Ollama archive.")
            bundle.extractall(target)
    else:
        with archive.open("rb") as source:
            if archive.name.endswith(".zst"):
                import zstandard
                with zstandard.ZstdDecompressor().stream_reader(source) as reader:
                    with tarfile.open(fileobj=reader, mode="r|") as bundle:
                        bundle.extractall(target, filter="data")
            else:
                with tarfile.open(fileobj=source, mode="r:gz") as bundle:
                    bundle.extractall(target, filter="data")


def install_runtime(root, report):
    binary = runtime_executable(root)
    if binary.is_file():
        report("Ollama is already installed.")
        return
    asset = asset_name()
    with tempfile.TemporaryDirectory(prefix="download-", dir=root) as temporary:
        temporary = Path(temporary)
        archive = temporary / asset
        download(f"https://github.com/ollama/ollama/releases/download/v{OLLAMA_VERSION}/{asset}",
                 archive, ASSETS[asset], report)
        unpacked = temporary / "unpacked"
        unpacked.mkdir()
        report("Unpacking Ollama...")
        extract_archive(archive, unpacked)
        expected = binary.relative_to(binary.parent if sys.platform != "linux" else binary.parent.parent)
        if not (unpacked / expected).is_file():
            raise ValueError("The Ollama archive is missing its program.")
        unpacked.rename(root / f"ollama-{OLLAMA_VERSION}")
    binary.chmod(binary.stat().st_mode | 0o700)


def child_env(root):
    env = os.environ.copy()
    # Native Ollama must use its own libraries, not the frozen app's library path.
    for name in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
        original = env.get(name + "_ORIG")
        if original is None:
            env.pop(name, None)
        else:
            env[name] = original
    env.update(OLLAMA_HOST="127.0.0.1:11435", OLLAMA_NO_CLOUD="1",
               OLLAMA_CONTEXT_LENGTH="4096", OLLAMA_KEEP_ALIVE="0",
               OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="1",
               PYINSTALLER_RESET_ENVIRONMENT="1")
    return env


def command(args, **kwargs):
    if sys.platform == "win32":
        kwargs.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return subprocess.run([str(a) for a in args], check=True, capture_output=True,
                          text=True, **kwargs)


def launch_args(root, role):
    app = str(executable(root))
    return [app, "--serve-ollama"] if role == "ollama" else [app, "--config", str(root / "config.toml"), "watch"]


def unit_text(args, after="network.target"):
    # systemd specifiers and environment expansion are independent of shell quoting.
    if any("\n" in a or "\r" in a for a in args):
        raise ValueError("Newlines are not allowed in startup paths.")
    quoted = " ".join(json.dumps(a, ensure_ascii=False).replace("%", "%%").replace("$", "$$") for a in args)
    return (f"[Unit]\nDescription=Screenshot Renamer\nAfter={after}\n"
            f"[Service]\nType=simple\nExecStart={quoted}\n"
            "Restart=on-failure\nRestartSec=5\nTimeoutStopSec=190\nNice=10\nUMask=0077\n"
            "[Install]\nWantedBy=default.target\n")


def startup_name(role):
    return "screenshot-renamer-ollama" if role == "ollama" else "screenshot-renamer"


def install_startup(root, role, report):
    args = launch_args(root, role)
    name = startup_name(role)
    if sys.platform == "linux":
        units = Path.home() / ".config/systemd/user"
        units.mkdir(parents=True, exist_ok=True)
        after = "network.target" if role == "ollama" else "screenshot-renamer-ollama.service"
        (units / f"{name}.service").write_text(unit_text(args, after), encoding="utf-8")
        command(["systemctl", "--user", "daemon-reload"])
        command(["systemctl", "--user", "enable", f"{name}.service"])
        command(["systemctl", "--user", "restart", f"{name}.service"])
        linger = subprocess.run(["loginctl", "enable-linger", str(os.getuid())], capture_output=True)
        if linger.returncode:
            report("Automatic startup is ready at sign-in; this system did not allow startup before sign-in.")
    elif sys.platform == "darwin":
        agents = Path.home() / "Library/LaunchAgents"
        agents.mkdir(parents=True, exist_ok=True)
        label = f"com.{name}"
        path = agents / f"{label}.plist"
        data = {"Label": label, "ProgramArguments": args, "RunAtLoad": True,
                "KeepAlive": True, "ThrottleInterval": 10,
                "StandardOutPath": str(root / "logs" / f"{name}.log"),
                "StandardErrorPath": str(root / "logs" / f"{name}.log"),
                "EnvironmentVariables": {"PYINSTALLER_RESET_ENVIRONMENT": "1"}}
        path.write_bytes(plistlib.dumps(data))
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{label}"], capture_output=True)
        command(["launchctl", "bootstrap", f"gui/{os.getuid()}", path])
    elif sys.platform == "win32":
        env = child_env(root)
        env.update(SR_TASK="ScreenshotRenamerOllama" if role == "ollama" else "ScreenshotRenamer",
                   SR_EXE=args[0], SR_ARGS=subprocess.list2cmdline(args[1:]))
        script = """
$ErrorActionPreference = 'Stop'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute $env:SR_EXE -Argument $env:SR_ARGS
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $env:SR_TASK -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $env:SR_TASK
"""
        command(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], env=env)
    else:
        raise RuntimeError("Automatic startup is not supported on this operating system.")


def stop_startup(role, remove=False):
    name = startup_name(role)
    if sys.platform == "linux":
        subprocess.run(["systemctl", "--user", "stop", f"{name}.service"], capture_output=True)
        if remove:
            subprocess.run(["systemctl", "--user", "disable", f"{name}.service"], capture_output=True)
            (Path.home() / ".config/systemd/user" / f"{name}.service").unlink(missing_ok=True)
            command(["systemctl", "--user", "daemon-reload"])
    elif sys.platform == "darwin":
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/com.{name}"], capture_output=True)
        if remove:
            (Path.home() / "Library/LaunchAgents" / f"com.{name}.plist").unlink(missing_ok=True)
    elif sys.platform == "win32":
        env = os.environ.copy()
        env["SR_TASK"] = "ScreenshotRenamerOllama" if role == "ollama" else "ScreenshotRenamer"
        script = "Stop-ScheduledTask -TaskName $env:SR_TASK -ErrorAction SilentlyContinue"
        if remove:
            script += "; Unregister-ScheduledTask -TaskName $env:SR_TASK -Confirm:$false -ErrorAction SilentlyContinue"
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                       env=env, capture_output=True)


def serve():
    root = app_dir()
    (root / "logs").mkdir(parents=True, exist_ok=True)
    with (root / "logs/ollama.log").open("ab") as log:
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        if sys.platform == "win32" and getattr(sys, "frozen", False):
            import ctypes
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        return subprocess.call([str(runtime_executable(root)), "serve"], env=child_env(root),
                               stdin=subprocess.DEVNULL, stdout=log, stderr=log, **options)


def pull_model(report, model):
    from urllib.request import Request
    request = Request(ENDPOINT + "/api/pull",
                      data=json.dumps({"model": model, "stream": True}).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=120) as response:
        last = ""
        for line in response:
            item = json.loads(line)
            if "error" in item:
                raise RuntimeError("Ollama could not download the model. Check your internet connection and retry.")
            if item.get("total"):
                status = f"Downloading vision model: {int(item.get('completed', 0) * 100 / item['total'])}%"
            else:
                status = item.get("status", "")
            if status != last:
                report(status)
                last = status


def verify_vision(root):
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (500, 180), "white")
    draw = ImageDraw.Draw(image)
    draw.text((20, 30), "MATLAB: Index exceeds array bounds", fill="black", font_size=24)
    data = BytesIO()
    image.save(data, format="PNG")
    sanitize(HTTPVision(load(root / "config.toml")).propose(data.getvalue(), ""))


def wait_for_watcher(root, offset, timeout=60):
    log = root / "logs/watcher.log"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if log.exists() and b"Watching configured folders" in log.read_bytes()[offset:]:
            return
        time.sleep(0.2)
    raise RuntimeError("The background app did not start. Check folder permissions and the app logs.")


def install(folders, report=print):
    if not getattr(sys, "frozen", False):
        raise RuntimeError("Use a release download to run setup. Python source installs can use the CLI.")
    folders = validate_folders(folders)
    root = app_dir()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if shutil.disk_usage(root).free < 12 * 1024**3:
        raise RuntimeError("Setup needs at least 12 GB of free disk space for the downloads and model.")
    if sys.platform == "linux":
        command(["systemctl", "--user", "show-environment"])
    (root / "logs").mkdir(exist_ok=True)
    if (root / "config.toml").exists():
        existing = load(root / "config.toml")
        if existing.provider != "ollama" or existing.endpoint != ENDPOINT:
            raise ValueError("Existing settings use a different provider. They have been left unchanged.")
    report("Installing Screenshot Renamer...")
    install_runtime(root, report)
    stop_startup("watch")
    stop_startup("ollama")
    target = executable(root)
    source = Path(sys.executable).resolve()
    if source != target.resolve():
        temporary = root / (target.name + ".new")
        shutil.copy2(source, temporary)
        temporary.chmod(0o700)
        temporary.replace(target)
    resources = Path(getattr(sys, "_MEIPASS", root)) / "licenses"
    if resources.is_dir() and resources != root / "licenses":
        shutil.copytree(resources, root / "licenses", dirs_exist_ok=True)
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=True)
    write_config(root, folders)
    report("Starting the local vision service...")
    install_startup(root, "ollama", report)
    for attempt in range(90):
        try:
            request_json(ENDPOINT + "/api/version", timeout=2)
            break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError("Ollama did not start. Check the app's logs and try setup again.")
    report("Downloading the vision model. This may take several minutes...")
    pull_model(report, load(root / "config.toml").model)
    report("Checking image naming with a generated test image...")
    verify_vision(root)
    report("Enabling automatic screenshot renaming...")
    watcher_log = root / "logs/watcher.log"
    offset = watcher_log.stat().st_size if watcher_log.exists() else 0
    install_startup(root, "watch", report)
    wait_for_watcher(root, offset)
    report("Setup is complete. Use your usual screenshot shortcut.")


def gui(test=False):
    import tkinter as tk
    from tkinter import messagebox
    from tkinter.scrolledtext import ScrolledText
    window = tk.Tk()
    window.title("Screenshot Renamer")
    window.geometry("720x620")
    window.minsize(640, 520)
    tk.Label(window, text="Set up Screenshot Renamer", font=("", 18, "bold")).pack(pady=(16, 8))
    tk.Label(window, text="Name photos, downloads and screenshots on your computer.\n"
             "Setup downloads Ollama and a 3.4 GB vision model, then enables startup.\n"
             "Allow about 12 GB of free space. No Python or API key is needed.",
             justify="left", wraplength=680).pack(padx=20, anchor="w")
    tk.Label(window, text="Watch these folders (one full path per line):").pack(padx=20, pady=(14, 4), anchor="w")
    folders = tk.Text(window, height=6, wrap="none")
    folders.pack(padx=20, fill="x")
    existing = app_dir() / "config.toml"
    try:
        defaults = load(existing).directories if existing.exists() else common_folders()
        folders.insert("1.0", "\n".join(str(p) for p in defaults))
    except Exception:
        messagebox.showerror("Settings need attention", "Existing settings could not be read. They will not be overwritten.")
    tk.Label(window, text="New supported images are renamed, whatever their original filename.\n"
             "Subfolders and clipboard-only images are not included. Custom saved filters still apply.\n"
             "Downloads are subject to the Ollama and Gemma terms (linked in the release notes).",
             justify="left", wraplength=680).pack(padx=20, pady=10, anchor="w")
    output = ScrolledText(window, height=8, state="disabled", wrap="word")
    output.pack(padx=20, fill="both", expand=True)
    events = Queue()
    busy = False
    def append(message):
        output.configure(state="normal")
        output.insert("end", message + "\n")
        output.see("end")
        output.configure(state="disabled")
    def work(action):
        nonlocal busy
        if busy:
            return
        selected = []
        if action == "install":
            try:
                selected = validate_folders([s.strip() for s in folders.get("1.0", "end").splitlines() if s.strip()])
            except ValueError as error:
                messagebox.showerror("Choose folders", str(error))
                return
        busy = True
        install_button.configure(state="disabled")
        stop_button.configure(state="disabled")
        def run():
            try:
                if action == "install":
                    install(selected, events.put)
                else:
                    stop_startup("watch", remove=True)
                    stop_startup("ollama", remove=True)
                    events.put("Background startup stopped. Your images, settings and model have been kept.")
            except Exception as error:
                import traceback
                logs = app_dir() / "logs"
                try:
                    logs.mkdir(parents=True, exist_ok=True)
                    with (logs / "setup.log").open("a", encoding="utf-8") as log:
                        traceback.print_exc(file=log)
                except OSError:
                    pass
                # Do not put provider responses or subprocess arguments in the setup window.
                events.put(f"Setup could not finish ({type(error).__name__}). Check disk space, internet access and app logs, then retry.")
            finally:
                events.put(None)
        Thread(target=run, daemon=True).start()
    buttons = tk.Frame(window)
    buttons.pack(pady=12)
    install_button = tk.Button(buttons, text="Install / repair", command=lambda: work("install"))
    install_button.pack(side="left", padx=8)
    stop_button = tk.Button(buttons, text="Stop background startup", command=lambda: work("stop"))
    stop_button.pack(side="left", padx=8)
    def poll():
        nonlocal busy
        try:
            while True:
                message = events.get_nowait()
                if message is None:
                    busy = False
                    install_button.configure(state="normal")
                    stop_button.configure(state="normal")
                else:
                    append(message)
        except Empty:
            pass
        window.after(100, poll)
    def close():
        if busy:
            messagebox.showinfo("Setup is running", "Please wait for setup to finish before closing this window.")
        else:
            window.destroy()
    window.protocol("WM_DELETE_WINDOW", close)
    poll()
    if test:
        window.after(500, window.destroy)
    window.mainloop()
    return 0
