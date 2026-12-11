from datetime import date
from io import BytesIO
from pathlib import Path
from threading import Thread
import time

from PIL import Image
import pytest
from watchdog.events import FileCreatedEvent, FileMovedEvent

from screenshot_renamer.config import Config, load
from screenshot_renamer.core import destination, fingerprint, move_no_replace, process, sanitize
from screenshot_renamer.watcher import Watcher
from screenshot_renamer.cli import main


class Fake:
    def __init__(self, answer="orbital-plane-diagram", error=False):
        self.answer, self.error, self.calls = answer, error, 0

    def propose(self, image, text):
        self.calls += 1
        with Image.open(BytesIO(image)) as copy:
            assert max(copy.size) <= 1280
        if self.error:
            raise RuntimeError("SECRET provider response")
        return self.answer


@pytest.fixture
def config(tmp_path):
    return Config(directories=[tmp_path], settle_seconds=0.1, file_timeout=2)


def save(path):
    Image.new("RGB", (32, 32), "blue").save(path)
    return path.read_bytes()


@pytest.mark.parametrize("value", ["", "../secret", "a/b", "a\\b", "CON", "NUL.txt",
                                    "LPT1", "..", "💥", "a\nb", "／secret", "\x00"])
def test_reject_names(value):
    with pytest.raises(ValueError):
        sanitize(value)


def test_sanitize():
    assert sanitize("MATLAB: Index out of bounds!") == "matlab-index-out-of-bounds"
    assert sanitize("Café chart") == "cafe-chart"
    assert len(sanitize("a" * 200)) == 100


def test_collision_and_bytes(tmp_path, config):
    source = tmp_path / "Screenshot.PNG"
    original = save(source)
    existing = tmp_path / "2026-12-10_orbital-plane-diagram.PNG"
    existing.write_bytes(b"occupied")
    result = process(source, config, Fake(), date(2026, 12, 10), dry_run=False)
    assert result.name == "2026-12-10_orbital-plane-diagram-2.PNG"
    assert result.read_bytes() == original
    assert existing.read_bytes() == b"occupied"
    assert not source.exists()


def test_racing_destination(tmp_path, config, monkeypatch):
    import screenshot_renamer.core as core
    source = tmp_path / "Screenshot.png"
    original = save(source)
    real = core.move_no_replace
    calls = []
    def race(src, dst, expected):
        if not calls:
            dst.write_bytes(b"other process")
        calls.append(dst)
        real(src, dst, expected)
    monkeypatch.setattr(core, "move_no_replace", race)
    result = process(source, config, Fake(), dry_run=False)
    assert result.name.endswith("-2.png")
    assert calls[0].read_bytes() == b"other process"
    assert result.read_bytes() == original


def test_no_replace(tmp_path):
    source, target = tmp_path / "a.png", tmp_path / "b.png"
    original = save(source)
    target.write_bytes(b"occupied")
    with pytest.raises(FileExistsError):
        move_no_replace(source, target, fingerprint(source))
    assert source.read_bytes() == original
    assert target.read_bytes() == b"occupied"


def test_dry_run_and_failure(tmp_path, config):
    path = tmp_path / "Screenshot.png"
    original = save(path)
    target = process(path, config, Fake(), dry_run=True)
    assert not target.exists()
    assert path.read_bytes() == original
    with pytest.raises(RuntimeError):
        process(path, config, Fake(error=True), dry_run=False)
    assert path.read_bytes() == original


def test_incomplete_write(tmp_path, config):
    path = tmp_path / "Screenshot.png"
    buffer = BytesIO()
    Image.new("RGB", (40, 40)).save(buffer, format="PNG")
    raw = buffer.getvalue()
    path.write_bytes(raw[:20])
    def finish():
        time.sleep(0.25)
        with path.open("ab") as file:
            file.write(raw[20:])
    thread = Thread(target=finish)
    thread.start()
    result = process(path, config, Fake(), dry_run=False)
    thread.join()
    assert result.read_bytes() == raw


def test_never_completed(tmp_path, config):
    config.file_timeout = 0.3
    path = tmp_path / "bad.png"
    path.write_bytes(b"incomplete")
    with pytest.raises(TimeoutError):
        process(path, config, Fake(), dry_run=False)
    assert path.read_bytes() == b"incomplete"


def test_changed_during_inference(tmp_path, config):
    path = tmp_path / "Screenshot.png"
    save(path)
    class Changing(Fake):
        def propose(self, image, text):
            path.write_bytes(b"new content")
            return "chart"
    with pytest.raises(ValueError):
        process(path, config, Changing(), dry_run=False)
    assert path.read_bytes() == b"new content"


def test_path_budget():
    path = Path("/") / ("x" * 220) / "a.png"
    result = destination(path, "a" * 100, date.today())
    assert len(str(result)) <= 259
    with pytest.raises(ValueError):
        destination(Path("/") / ("x" * 250) / "a.png", "chart", date.today())


def test_bounded_queue_and_duplicates(tmp_path, config):
    config.queue_size = 1
    fake = Fake()
    watcher = Watcher(config, fake)
    first, second = tmp_path / "first.png", tmp_path / "second.png"
    save(first)
    save(second)
    watcher.on_created(FileCreatedEvent(str(first)))
    watcher.on_created(FileCreatedEvent(str(first)))
    watcher.on_moved(FileMovedEvent("outside.png", str(first)))
    watcher.submit(second)
    assert watcher.queue.qsize() == 1
    assert watcher.pending == {first}


def wait_until(predicate, timeout=8):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("condition did not become true")


def test_real_watcher_renames_exactly_once(tmp_path, config):
    old = tmp_path / "old.png"
    save(old)
    fake = Fake()
    watcher = Watcher(config, fake).start()
    try:
        source = tmp_path / "Screenshot.png"
        raw = save(source)
        wait_until(lambda: not source.exists())
        watcher.queue.join()
        time.sleep(0.5)
        files = [p for p in tmp_path.iterdir() if p != old]
        assert len(files) == 1
        assert files[0].read_bytes() == raw
        assert fake.calls == 1
        assert old.exists()
    finally:
        watcher.close()


def test_watch_move_filter_and_dry_run(tmp_path, config, capsys):
    config.patterns = ["Screenshot*.png"]
    fake = Fake()
    watcher = Watcher(config, fake, dry_run=True).start()
    try:
        save(tmp_path / "ignore.png")
        outside = tmp_path.parent / (tmp_path.name + "-external.png")
        raw = save(outside)
        target = tmp_path / "Screenshot-moved.png"
        outside.rename(target)
        wait_until(lambda: fake.calls == 1)
        watcher.queue.join()
        watcher.submit(target)
        time.sleep(0.2)
        assert fake.calls == 1
        assert target.read_bytes() == raw
        assert "orbital-plane-diagram" in capsys.readouterr().out
    finally:
        watcher.close()


def test_failure_logs_are_private(tmp_path, config, caplog):
    fake = Fake(error=True)
    watcher = Watcher(config, fake).start()
    try:
        path = tmp_path / "SECRET.png"
        raw = save(path)
        wait_until(lambda: fake.calls == 1)
        watcher.queue.join()
        assert path.read_bytes() == raw
        assert "SECRET" not in caplog.text
        assert "RuntimeError" in caplog.text
    finally:
        watcher.close()


def test_cloud_requires_opt_in():
    with pytest.raises(ValueError):
        Config(provider="openai", endpoint="https://example.com/v1").validate()


def test_config_validation(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('directories = ["relative"]')
    with pytest.raises(ValueError):
        load(path)
    for values in ({"queue_size": 0}, {"settle_seconds": float("nan")},
                   {"provider": "unknown"}, {"ocr": "yes"}):
        with pytest.raises(ValueError):
            Config(**values).validate()


def test_cli_preview_default(tmp_path, monkeypatch):
    import screenshot_renamer.cli as cli
    path = tmp_path / "Screenshot.png"
    raw = save(path)
    conf = tmp_path / "settings.toml"
    conf.write_text('settle_seconds = 0.1\nfile_timeout = 2.0')
    fake = Fake()
    monkeypatch.setattr(cli, "HTTPVision", lambda config: fake)
    assert main(["--config", str(conf), "rename-one", str(path)]) == 0
    assert path.read_bytes() == raw
    assert main(["--config", str(conf), "rename-one", str(path), "--apply"]) == 0
    assert not path.exists()


def test_missing_ocr_is_optional(monkeypatch, caplog):
    from screenshot_renamer.core import ocr_text
    monkeypatch.setattr("screenshot_renamer.core.shutil.which", lambda name: None)
    assert ocr_text(Image.new("RGB", (10, 10))) == ""


def test_unsupported_safe_move_leaves_source(tmp_path, config, monkeypatch):
    source = tmp_path / "Screenshot.png"
    raw = save(source)
    def unsupported(*args, **kwargs):
        raise OSError("filesystem does not support safe move")
    monkeypatch.setattr("screenshot_renamer.core.move_no_replace", unsupported)
    with pytest.raises(OSError):
        process(source, config, Fake(), dry_run=False)
    assert source.read_bytes() == raw


def test_resized_copy_preserves_large_original(tmp_path, config):
    source = tmp_path / "Screenshot.png"
    Image.new("RGB", (3000, 1500), "green").save(source)
    raw = source.read_bytes()
    result = process(source, config, Fake(), dry_run=False)
    assert result.read_bytes() == raw


def test_symlink_rejected(tmp_path, config):
    source = tmp_path / "real.png"
    save(source)
    link = tmp_path / "link.png"
    try:
        link.symlink_to(source)
    except OSError:
        pytest.skip("symlink privileges unavailable")
    with pytest.raises(ValueError):
        process(link, config, Fake(), dry_run=False)
    assert source.exists()


def test_native_history_suppression(config):
    from types import SimpleNamespace
    watcher = Watcher(config, Fake())
    emitter = SimpleNamespace(suppress_history=False)
    class ObserverStub:
        emitters = [emitter]
        def schedule(self, *args, **kwargs):
            pass
        def start(self):
            assert emitter.suppress_history is True
        def stop(self):
            pass
        def join(self):
            pass
    watcher.observer = ObserverStub()
    watcher.start()
    watcher.close()


def test_idle_worker_stops_without_polling(config):
    watcher = Watcher(config, Fake()).start()
    watcher.close()
    assert not watcher.worker.is_alive()


def test_watch_sigterm_is_graceful(tmp_path):
    import os
    import signal
    import subprocess
    import sys
    if os.name == "nt":
        pytest.skip("Windows process termination does not deliver POSIX SIGTERM")
    config = tmp_path / "settings.toml"
    config.write_text(f"directories = ['{tmp_path.as_posix()}']\n")
    log = tmp_path / "watch.log"
    with log.open("w") as output:
        child = subprocess.Popen([sys.executable, "-m", "screenshot_renamer.cli",
                                  "--config", str(config), "watch"],
                                 stdout=output, stderr=output)
    try:
        wait_until(lambda: "Watching configured folders" in log.read_text())
        child.send_signal(signal.SIGTERM)
        assert child.wait(timeout=5) == 0
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()


@pytest.mark.parametrize("extension,format", [
    (".png", "PNG"), (".jpg", "JPEG"), (".jpeg", "JPEG"), (".jpe", "JPEG"),
    (".jfif", "JPEG"), (".webp", "WEBP"), (".gif", "GIF"), (".avif", "AVIF"),
    (".bmp", "BMP"), (".tif", "TIFF"), (".tiff", "TIFF"), (".ico", "ICO"),
])
def test_image_formats_preserve_original_bytes(tmp_path, config, extension, format):
    from PIL import features
    if format == "AVIF" and not features.check("avif"):
        pytest.skip("This Pillow build has no AVIF codec")
    source = tmp_path / ("download-18273" + extension)
    Image.new("RGB", (32, 32), "red").save(source, format=format)
    raw = source.read_bytes()
    result = process(source, config, Fake("red-square"), dry_run=False)
    assert result.suffix == extension
    assert result.read_bytes() == raw
    assert not source.exists()


def test_animated_gif_preserves_all_frames(tmp_path, config):
    source = tmp_path / "animation.gif"
    frames = [Image.new("RGB", (32, 32), color) for color in ("red", "blue")]
    frames[0].save(source, save_all=True, append_images=frames[1:], duration=100, loop=0)
    raw = source.read_bytes()
    result = process(source, config, Fake("red-square-animation"), dry_run=False)
    assert result.read_bytes() == raw
    with Image.open(result) as image:
        assert image.n_frames == 2


def test_photo_orientation_changes_only_the_preview(tmp_path, config):
    source = tmp_path / "IMG_1245.jpg"
    image = Image.new("RGB", (40, 20), "green")
    exif = Image.Exif()
    exif[274] = 6
    image.save(source, exif=exif)
    raw = source.read_bytes()
    class Oriented(Fake):
        def propose(self, data, text):
            with Image.open(BytesIO(data)) as preview:
                assert preview.size == (20, 40)
            return "portrait-photo"
    result = process(source, config, Oriented(), dry_run=False)
    assert result.read_bytes() == raw


@pytest.mark.parametrize("delivery", ["save", "finish-download", "move-in"])
def test_generic_image_names_are_renamed_once(tmp_path, config, delivery):
    outside = tmp_path.parent / (tmp_path.name + "-outside.jpg")
    if delivery == "move-in":
        Image.new("RGB", (32, 32), "green").save(outside)
    old = tmp_path / "existing-photo.jpg"
    Image.new("RGB", (32, 32), "red").save(old)
    fake = Fake("green-square")
    watcher = Watcher(config, fake).start()
    try:
        source = tmp_path / "download-17295.jpg"
        if delivery == "save":
            Image.new("RGB", (32, 32), "green").save(source)
        elif delivery == "finish-download":
            partial = tmp_path / "download-17295.jpg.crdownload"
            Image.new("RGB", (32, 32), "green").save(partial, format="JPEG")
            raw = partial.read_bytes()
            time.sleep(0.2)
            assert fake.calls == 0
            partial.rename(source)
        else:
            outside.rename(source)
        raw = source.read_bytes()
        wait_until(lambda: not source.exists())
        watcher.queue.join()
        time.sleep(0.3)
        results = [path for path in tmp_path.glob("*.jpg") if path != old]
        assert len(results) == 1
        assert results[0].read_bytes() == raw
        assert fake.calls == 1
        assert old.exists()
    finally:
        watcher.close()
        outside.unlink(missing_ok=True)
