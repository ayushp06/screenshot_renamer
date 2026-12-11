import argparse
import logging
import os
from pathlib import Path
import shutil
import signal
import sys
import time

from .config import load
from .core import process
from .providers import HTTPVision, request_json
from .watcher import Watcher

log = logging.getLogger(__name__)


def doctor(config):
    ok = True
    if not config.directories:
        print("Folders: FAIL (none configured)")
        ok = False
    for index, folder in enumerate(config.directories, 1):
        valid = folder.is_dir() and os.access(folder, os.R_OK | os.W_OK | os.X_OK)
        print(f"Folder {index}: {'OK' if valid else 'FAIL'}")
        ok &= valid
    if config.provider == "ollama":
        try:
            result = request_json(config.endpoint.rstrip("/") + "/api/tags", timeout=config.request_timeout)
            names = {m["name"] for m in result["models"]}
            valid = config.model in names or config.model + ":latest" in names
            print("Ollama reachable; configured model: " + ("OK" if valid else "MISSING"))
            ok &= valid
        except Exception as error:
            print(f"Ollama: FAIL ({type(error).__name__})")
            ok = False
    else:
        valid = bool(os.environ.get(config.api_key_env))
        print("Cloud opt-in: OK; API key environment: " + ("OK" if valid else "MISSING"))
        ok &= valid
    available = bool(shutil.which("tesseract"))
    print(f"OCR: {'available' if available else 'unavailable'}; enabled: {config.ocr}")
    return 0 if ok else 1


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    watch = commands.add_parser("watch")
    watch.add_argument("--dry-run", action="store_true")
    one = commands.add_parser("rename-one")
    one.add_argument("path", type=Path)
    mode = one.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    commands.add_parser("doctor")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        config = load(args.config)
        if args.command == "doctor":
            return doctor(config)
        provider = HTTPVision(config)
        if args.command == "rename-one":
            target = process(args.path, config, provider, dry_run=not args.apply)
            print(target)
            return 0
        watcher = Watcher(config, provider, args.dry_run).start()
        def stop(signum, frame):
            raise KeyboardInterrupt
        previous_handler = signal.signal(signal.SIGTERM, stop)
        log.info("Watching configured folders")
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            signal.signal(signal.SIGTERM, previous_handler)
            watcher.close()
        return 0
    except Exception as error:
        log.error("Operation failed (%s); check configuration and provider", type(error).__name__)
        return 1


if __name__ == "__main__":
    sys.exit(main())
