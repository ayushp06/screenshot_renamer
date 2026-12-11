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
        source = root / "Screenshot.png"
        try:
            Image.new("RGB", (50, 50), "blue").save(source)
            raw = source.read_bytes()
            deadline = time.monotonic() + 15
            while source.exists() and time.monotonic() < deadline:
                time.sleep(0.1)
            assert not source.exists()
            watcher.queue.join()
            time.sleep(1)
            files = list(root.glob("*.png"))
            assert len(files) == 1 and files[0].read_bytes() == raw
            assert provider.calls == 1
        finally:
            watcher.close()
    return 0
