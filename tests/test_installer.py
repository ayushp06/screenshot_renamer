from io import BytesIO
import json
from pathlib import Path
import plistlib
import stat
import subprocess
import sys
import tarfile
import zipfile

import pytest

from screenshot_renamer import installer as setup
from screenshot_renamer.config import load


@pytest.mark.parametrize("system,machine,expected", [
    ("linux", "x86_64", "ollama-linux-amd64.tar.zst"),
    ("linux", "aarch64", "ollama-linux-arm64.tar.zst"),
    ("win32", "AMD64", "ollama-windows-amd64.zip"),
    ("win32", "ARM64", "ollama-windows-arm64.zip"),
    ("darwin", "arm64", "ollama-darwin.tgz"),
    ("darwin", "x86_64", "ollama-darwin.tgz"),
])
def test_asset_selection(monkeypatch, system, machine, expected):
    monkeypatch.setattr(setup.sys, "platform", system)
    monkeypatch.setattr(setup.platform, "machine", lambda: machine)
    assert setup.asset_name() == expected
    assert len(setup.ASSETS[expected]) == 64


def test_unsupported_architecture(monkeypatch):
    monkeypatch.setattr(setup.platform, "machine", lambda: "mips")
    with pytest.raises(RuntimeError):
        setup.asset_name()


def test_folders_require_explicit_locations(tmp_path):
    assert setup.validate_folders([tmp_path, tmp_path]) == [tmp_path.resolve()]
    for folders in ([], [Path.home()], [Path(tmp_path.anchor)], [Path("relative")]):
        with pytest.raises(ValueError):
            setup.validate_folders(folders)


def test_config_repair_keeps_custom_settings(tmp_path):
    setup.write_config(tmp_path, [tmp_path])
    path = tmp_path / "config.toml"
    path.write_text(path.read_text().replace('ocr = false', 'ocr = true') +
                    'request_timeout = 240.0\n')
    selected = tmp_path / "another folder"
    selected.mkdir()
    setup.write_config(tmp_path, [selected])
    config = load(path)
    assert config.directories == [selected]
    assert config.ocr is True
    assert config.request_timeout == 240
    assert config.endpoint == setup.ENDPOINT
    assert config.patterns == []


def test_foreign_config_is_preserved(tmp_path):
    path = tmp_path / "config.toml"
    content = 'endpoint = "http://localhost:11434"\n'
    path.write_text(content)
    with pytest.raises(ValueError):
        setup.write_config(tmp_path, [tmp_path])
    assert path.read_text() == content


@pytest.mark.parametrize("name", ["../escape", "/absolute", "C:/escape", "a\\escape"])
def test_unsafe_zip_rejected(tmp_path, name):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(name, "bad")
    # Windows ZipInfo normalizes separators while writing; craft the raw header too.
    if "\\" in name:
        archive.write_bytes(archive.read_bytes().replace(name.replace("\\", "/").encode(), name.encode()))
    with pytest.raises(ValueError):
        setup.extract_archive(archive, tmp_path / "out")


def test_zip_symlink_rejected(tmp_path):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        member = zipfile.ZipInfo("link")
        member.external_attr = (stat.S_IFLNK | 0o777) << 16
        bundle.writestr(member, "/outside")
    with pytest.raises(ValueError):
        setup.extract_archive(archive, tmp_path / "out")


def test_tar_traversal_rejected(tmp_path):
    archive = tmp_path / "bad.tgz"
    with tarfile.open(archive, "w:gz") as bundle:
        member = tarfile.TarInfo("../escape")
        member.size = 3
        bundle.addfile(member, BytesIO(b"bad"))
    with pytest.raises(tarfile.FilterError):
        setup.extract_archive(archive, tmp_path / "out")
    assert not (tmp_path / "escape").exists()


def test_download_checksum(monkeypatch, tmp_path):
    from hashlib import sha256
    class Response(BytesIO):
        headers = {"Content-Length": "5"}
    monkeypatch.setattr(setup, "urlopen", lambda *a, **kw: Response(b"hello"))
    target = tmp_path / "download"
    setup.download("https://example.com", target, sha256(b"hello").hexdigest(), lambda message: None)
    assert target.read_bytes() == b"hello"
    bad = tmp_path / "bad"
    with pytest.raises(ValueError):
        setup.download("https://example.com", bad, "0" * 64, lambda message: None)
    assert not bad.exists()


def test_systemd_quotes_paths():
    text = setup.unit_text(["/a folder/100%/$app", "--config", "/a/b"])
    assert '"/a folder/100%%/$$app"' in text
    assert "Restart=on-failure" in text
    with pytest.raises(ValueError):
        setup.unit_text(["/new\nline"])


@pytest.mark.parametrize("system", ["linux", "darwin", "win32"])
def test_startup_uses_absolute_paths(tmp_path, monkeypatch, system):
    calls = []
    home = tmp_path / "home"
    home.mkdir()
    root = home / "app with spaces"
    root.mkdir()
    monkeypatch.setattr(setup.sys, "platform", system)
    monkeypatch.setattr(setup.Path, "home", lambda: home)
    monkeypatch.setattr(setup, "command", lambda args, **kw: calls.append((args, kw)))
    monkeypatch.setattr(setup.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0))
    if system == "darwin" and not hasattr(setup.os, "getuid"):
        monkeypatch.setattr(setup.os, "getuid", lambda: 1000, raising=False)
    if system == "linux" and not hasattr(setup.os, "getuid"):
        monkeypatch.setattr(setup.os, "getuid", lambda: 1000, raising=False)
    setup.install_startup(root, "watch", lambda message: None)
    if system == "linux":
        text = (home / ".config/systemd/user/screenshot-renamer.service").read_text()
        assert json.dumps(str(root / "screenshot-renamer")) in text
        assert json.dumps(str(root / "config.toml")) in text
    elif system == "darwin":
        data = plistlib.loads((home / "Library/LaunchAgents/com.screenshot-renamer.plist").read_bytes())
        assert data["ProgramArguments"] == setup.launch_args(root, "watch")
        assert all(Path(p).is_absolute() for p in (data["ProgramArguments"][0], data["ProgramArguments"][2]))
    else:
        env = calls[0][1]["env"]
        assert env["SR_EXE"] == str(root / "screenshot-renamer.exe")
        assert env["SR_ARGS"] == subprocess.list2cmdline(["--config", str(root / "config.toml"), "watch"])
        assert "Register-ScheduledTask" in calls[0][0][-1]


@pytest.mark.parametrize("vision_fails", [False, True])
def test_install_checks_vision_before_enabling_watcher(tmp_path, monkeypatch, vision_fails):
    source = tmp_path / "downloaded-executable"
    source.write_bytes(b"standalone program")
    root = tmp_path / "installed"
    folder = tmp_path / "Screenshots"
    calls = []
    monkeypatch.setattr(setup.sys, "frozen", True, raising=False)
    monkeypatch.setattr(setup.sys, "executable", str(source))
    monkeypatch.setattr(setup, "app_dir", lambda: root)
    monkeypatch.setattr(setup.shutil, "disk_usage", lambda path: type("Disk", (), {"free": 20 * 1024**3})())
    monkeypatch.setattr(setup, "command", lambda *a, **kw: None)
    monkeypatch.setattr(setup, "install_runtime", lambda *a: calls.append("runtime"))
    monkeypatch.setattr(setup, "stop_startup", lambda role: calls.append("stop-" + role))
    monkeypatch.setattr(setup, "install_startup", lambda root, role, report: calls.append("start-" + role))
    monkeypatch.setattr(setup, "request_json", lambda *a, **kw: {"version": "fake"})
    monkeypatch.setattr(setup, "pull_model", lambda report, model: calls.append("model"))
    monkeypatch.setattr(setup, "wait_for_watcher", lambda *a: calls.append("watcher-ready"))
    def verify(root):
        calls.append("vision")
        if vision_fails:
            raise RuntimeError("fake model failure")
    monkeypatch.setattr(setup, "verify_vision", verify)
    if vision_fails:
        with pytest.raises(RuntimeError):
            setup.install([folder], lambda message: None)
        assert "start-watch" not in calls
    else:
        setup.install([folder], lambda message: None)
        assert calls.index("vision") < calls.index("start-watch") < calls.index("watcher-ready")
    assert setup.executable(root).read_bytes() == source.read_bytes()
    assert load(root / "config.toml").directories == [folder]


def test_server_environment_is_local_and_unloads_models(tmp_path):
    env = setup.child_env(tmp_path)
    assert env["OLLAMA_NO_CLOUD"] == "1"
    assert env["OLLAMA_HOST"] == "127.0.0.1:11435"
    assert env["OLLAMA_KEEP_ALIVE"] == "0"
    assert env["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def test_config_supports_non_bmp_paths(tmp_path):
    folder = tmp_path / "Screenshots-\U0001f680"
    setup.write_config(tmp_path, [folder])
    assert load(tmp_path / "config.toml").directories == [folder]


def test_frozen_library_path_does_not_leak_to_ollama(tmp_path, monkeypatch):
    monkeypatch.setenv("LD_LIBRARY_PATH", "/temporary/bundle")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/system/libraries")
    monkeypatch.setenv("DYLD_LIBRARY_PATH", "/temporary/bundle")
    monkeypatch.delenv("DYLD_LIBRARY_PATH_ORIG", raising=False)
    env = setup.child_env(tmp_path)
    assert env["LD_LIBRARY_PATH"] == "/system/libraries"
    assert "DYLD_LIBRARY_PATH" not in env


def test_watcher_readiness_requires_a_new_log_entry(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    log = logs / "watcher.log"
    log.write_bytes(b"INFO: Watching configured folders\n")
    offset = log.stat().st_size
    with pytest.raises(RuntimeError):
        setup.wait_for_watcher(tmp_path, offset, timeout=0.01)
    with log.open("ab") as file:
        file.write(b"INFO: Watching configured folders\n")
    setup.wait_for_watcher(tmp_path, offset, timeout=0.01)


def test_model_download_uses_saved_model(monkeypatch):
    requests = []
    def response(request, **kwargs):
        requests.append(json.loads(request.data))
        return BytesIO(b'{"status":"success"}\n')
    monkeypatch.setattr(setup, "urlopen", response)
    setup.pull_model(lambda message: None, "my-local-vision-model")
    assert requests == [{"model": "my-local-vision-model", "stream": True}]


@pytest.mark.parametrize("patterns,expected", [
    (setup.LEGACY_SCREENSHOT_PATTERNS, []),
    (["photo-*.jpg"], ["photo-*.jpg"]),
    ([], []),
])
def test_upgrade_removes_only_the_old_installer_filter(tmp_path, patterns, expected):
    setup.write_config(tmp_path, [tmp_path])
    path = tmp_path / "config.toml"
    content = path.read_text().replace("patterns = []", "patterns = " + json.dumps(patterns))
    path.write_text(content)
    setup.write_config(tmp_path, [tmp_path])
    assert load(path).patterns == expected
