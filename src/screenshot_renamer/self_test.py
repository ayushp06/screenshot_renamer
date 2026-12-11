"""Offline check used to test each built download before release."""
from pathlib import Path
import tempfile
import time

from PIL import Image
from .config import Config
from .core import sanitize
from .watcher import Watcher


def run():
    class FakeVision:
        calls = 0
        def propose(self, image, text):
            self.calls += 1
            return "release-test-image"
    assert sanitize("Release: Test Image") == "release-test-image"
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        provider = FakeVision()
        watcher = Watcher(Config(directories=[root], settle_seconds=0.1), provider).start()
        try:
            for index, (name, format) in enumerate([
                ("download-12345.jpg", "JPEG"), ("photo-animation.gif", "GIF"),
            ], 1):
                source = root / name
                if format == "GIF":
                    partial = root / (name + ".crdownload")
                    Image.new("RGB", (50, 50), "blue").save(partial, format=format)
                    partial.rename(source)
                else:
                    Image.new("RGB", (50, 50), "blue").save(source)
                raw = source.read_bytes()
                deadline = time.monotonic() + 15
                while source.exists() and time.monotonic() < deadline:
                    time.sleep(0.1)
                assert not source.exists()
                watcher.queue.join()
                time.sleep(0.3)
                results = list(root.glob("*" + source.suffix))
                assert len(results) == 1 and results[0].read_bytes() == raw
                assert provider.calls == index
        finally:
            watcher.close()
    return 0
