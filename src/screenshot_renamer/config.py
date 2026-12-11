from dataclasses import dataclass, field
from pathlib import Path
import math
import tomllib
from urllib.parse import urlsplit


@dataclass
class Config:
    directories: list[Path] = field(default_factory=list)
    patterns: list[str] = field(default_factory=list)
    provider: str = "ollama"
    model: str = "llama3.2-vision:11b"
    endpoint: str = "http://127.0.0.1:11434"
    cloud_opt_in: bool = False
    api_key_env: str = "OPENAI_API_KEY"
    ocr: bool = False
    max_dimension: int = 1280
    queue_size: int = 64
    settle_seconds: float = 1.0
    file_timeout: float = 30.0
    request_timeout: float = 120.0

    def validate(self):
        for name in ("max_dimension", "queue_size"):
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= 4096:
                raise ValueError(f"invalid {name}")
        for name in ("settle_seconds", "file_timeout", "request_timeout"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"invalid {name}")
        for name in ("ocr", "cloud_opt_in"):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f"invalid {name}")
        for name in ("model", "endpoint", "api_key_env"):
            if not isinstance(getattr(self, name), str) or not getattr(self, name).strip():
                raise ValueError(f"invalid {name}")
        if self.provider not in ("ollama", "openai"):
            raise ValueError("provider must be ollama or openai")
        if self.provider == "openai" and not self.cloud_opt_in:
            raise ValueError("cloud provider requires cloud_opt_in = true")
        url = urlsplit(self.endpoint)
        if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password:
            raise ValueError("invalid endpoint")
        if self.provider == "openai" and url.scheme != "https":
            raise ValueError("cloud endpoint requires HTTPS")
        if not isinstance(self.patterns, list) or not all(isinstance(p, str) for p in self.patterns):
            raise ValueError("patterns must be strings")
        if self.file_timeout <= self.settle_seconds:
            raise ValueError("file_timeout must exceed settle_seconds")
        return self


def load(path: Path) -> Config:
    with path.open("rb") as file:
        data = tomllib.load(file)
    directories = data.pop("directories", [])
    if not isinstance(directories, list) or not all(isinstance(p, str) for p in directories):
        raise ValueError("directories must be path strings")
    paths = [Path(p).expanduser() for p in directories]
    if any(not p.is_absolute() for p in paths):
        raise ValueError("directories must be absolute")
    return Config(directories=list(dict.fromkeys(p.resolve() for p in paths)), **data).validate()
