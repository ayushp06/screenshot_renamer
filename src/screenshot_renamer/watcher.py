from datetime import date
from fnmatch import fnmatch
import logging
from pathlib import Path
from queue import Queue, Full
from threading import Event, Lock, Thread
import time

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from .core import EXTENSIONS, fingerprint, process

log = logging.getLogger(__name__)


class Watcher(FileSystemEventHandler):
    def __init__(self, config, provider, dry_run=False):
        self.config, self.provider, self.dry_run = config, provider, dry_run
        self.queue = Queue(maxsize=config.queue_size)
        self.lock = Lock()
        self.pending = set()
        self.seen = {}
        self.suppressed = {}
        self.stop_event = Event()
        self.observer = Observer()
        self.worker = Thread(target=self._work, daemon=True)

    def on_created(self, event):
        if not event.is_directory:
            self.submit(event.src_path)

    def on_moved(self, event):
        if not event.is_directory:
            self.submit(event.dest_path)

    def submit(self, value):
        path = Path(value).absolute()
        if path.parent not in self.config.directories or path.suffix.lower() not in EXTENSIONS:
            return
        if self.config.patterns and not any(fnmatch(path.name, p) for p in self.config.patterns):
            return
        try:
            identity = fingerprint(path)
        except (OSError, ValueError):
            return
        with self.lock:
            now = time.monotonic()
            self.suppressed = {p: expiry for p, expiry in self.suppressed.items() if expiry > now}
            if path in self.pending or path in self.suppressed or self.seen.get(path) == identity:
                return
            try:
                self.queue.put_nowait((path, date.today()))
                self.pending.add(path)
            except Full:
                log.warning("Work queue full; new image left unchanged")

    def _suppress(self, path):
        with self.lock:
            self.suppressed[path] = time.monotonic() + 60

    def _work(self):
        while not self.stop_event.is_set():
            item = self.queue.get()
            if item is None:
                self.queue.task_done()
                break
            path, observed = item
            try:
                target = process(path, self.config, self.provider, observed, self.dry_run, self._suppress)
                log.info("Preview ready" if self.dry_run else "Screenshot renamed")
                # Preview is deliberately printed, never included in background logs.
                if self.dry_run:
                    print(target.name, flush=True)
                with self.lock:
                    if target.exists() and not self.dry_run:
                        self.seen[target] = fingerprint(target)
            except Exception as error:
                log.error("Screenshot left unchanged or recovery link retained (%s)", type(error).__name__)
            finally:
                with self.lock:
                    try:
                        self.seen[path] = fingerprint(path)
                    except (OSError, ValueError):
                        pass
                    self.pending.discard(path)
                    # Bound dedup memory; ordinary duplicates are covered by pending/suppressed.
                    while len(self.seen) > 4096:
                        self.seen.pop(next(iter(self.seen)))
                self.queue.task_done()

    def start(self):
        if not self.config.directories:
            raise ValueError("configure at least one explicit screenshot directory")
        for directory in self.config.directories:
            if not directory.is_dir():
                raise ValueError("configured directory is missing")
            self.observer.schedule(self, str(directory), recursive=False)
        # FSEvents otherwise replays captures saved before the watcher started.
        for emitter in self.observer.emitters:
            if hasattr(emitter, "suppress_history"):
                emitter.suppress_history = True
        self.observer.start()
        self.worker.start()
        return self

    def close(self):
        self.observer.stop()
        self.observer.join()
        self.stop_event.set()
        try:
            self.queue.put_nowait(None)
        except Full:
            pass
        self.worker.join(timeout=self.config.request_timeout + self.config.file_timeout + 35)
