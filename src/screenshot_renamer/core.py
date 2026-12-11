from datetime import date
from io import BytesIO
import logging
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import time
import unicodedata

from PIL import Image, ImageOps, UnidentifiedImageError

log = logging.getLogger(__name__)
EXTENSIONS = {".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp",
              ".gif", ".avif", ".bmp", ".tif", ".tiff", ".ico"}
RESERVED = {"con", "prn", "aux", "nul", "clock$",
            *(f"{prefix}{n}" for prefix in ("com", "lpt") for n in range(1, 10))}


def sanitize(value: str) -> str:
    if not isinstance(value, str) or len(value) > 1000:
        raise ValueError("invalid model output")
    value = unicodedata.normalize("NFKC", value).strip()
    if not value or any(c in value for c in "/\\") or ".." in value:
        raise ValueError("unsafe model output")
    if any(unicodedata.category(c).startswith("C") for c in value):
        raise ValueError("control character in output")
    if value.lower().split(".")[0] in RESERVED:
        raise ValueError("reserved filename")
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")[:100].rstrip("-")
    if not value or value in RESERVED or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise ValueError("invalid filename")
    return value


def fingerprint(path: Path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("only regular files are supported")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def read_stable(path, config):
    deadline = time.monotonic() + config.file_timeout
    previous = None
    unchanged_since = time.monotonic()
    while time.monotonic() < deadline:
        try:
            before = fingerprint(path)
            if before != previous:
                previous, unchanged_since = before, time.monotonic()
            elif time.monotonic() - unchanged_since >= config.settle_seconds:
                with Image.open(path) as image:
                    image.load()
                    ImageOps.exif_transpose(image, in_place=True)
                    image.thumbnail((config.max_dimension, config.max_dimension))
                    copy = image.convert("RGB")
                if fingerprint(path) == before:
                    return copy, before
        except (OSError, UnidentifiedImageError):
            previous = None
            unchanged_since = time.monotonic()
        time.sleep(min(0.1, config.settle_seconds))
    raise TimeoutError("image did not stabilize")


def ocr_text(image):
    executable = shutil.which("tesseract")
    if not executable:
        log.warning("OCR unavailable; continuing without OCR")
        return ""
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    try:
        result = subprocess.run([executable, "stdin", "stdout"], input=buffer.getvalue(),
                                capture_output=True, timeout=30, check=True)
        return result.stdout.decode("utf-8", errors="replace")[:12000]
    except (OSError, subprocess.SubprocessError):
        log.warning("OCR failed; continuing without OCR")
        return ""


def destination(path, stem, observed, number=1):
    suffix = "" if number == 1 else f"-{number}"
    # Conservative legacy Windows MAX_PATH budget, also safe on Linux/macOS.
    budget = min(240, 259 - len(str(path.parent)) - 1) - len(path.suffix) - 11 - len(suffix)
    if budget < 1:
        raise ValueError("directory path is too long")
    name = stem[:budget].rstrip("-")
    if not name:
        raise ValueError("filename is too long")
    result = path.with_name(f"{observed.isoformat()}_{name}{suffix}{path.suffix}")
    if len(str(result).encode("utf-16-le")) // 2 > 259:
        raise ValueError("path is too long")
    return result


def move_no_replace(source, target, expected):
    if fingerprint(source) != expected:
        raise ValueError("source changed during inference")
    if os.name == "nt":
        # Windows rename fails if the destination already exists.
        os.rename(source, target)
    else:
        # Atomic exclusive destination creation; never use POSIX rename (it overwrites).
        os.link(source, target, follow_symlinks=False)
        try:
            if fingerprint(source)[:4] != expected[:4]:
                raise ValueError("source changed during rename")
            source.unlink()
        except Exception:
            # Keep both links on a cleanup error: deleting either could lose new writes.
            raise


def process(path, config, provider, observed=None, dry_run=True, before_move=None):
    path = Path(path).absolute()
    if path.suffix.lower() not in EXTENSIONS:
        raise ValueError("unsupported image extension")
    image, expected = read_stable(path, config)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    text = ocr_text(image) if config.ocr else ""
    stem = sanitize(provider.propose(buffer.getvalue(), text))
    if fingerprint(path) != expected:
        raise ValueError("source changed during inference")
    observed = observed or date.today()
    for number in range(1, 10001):
        target = destination(path, stem, observed, number)
        if target == path or target.exists():
            continue
        if dry_run:
            return target
        if before_move:
            before_move(target)
        try:
            move_no_replace(path, target, expected)
            return target
        except FileExistsError:
            continue
    raise FileExistsError("too many filename collisions")
