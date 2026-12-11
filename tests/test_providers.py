import base64
from io import BytesIO
import json

import pytest

from screenshot_renamer.cli import doctor
from screenshot_renamer.config import Config
from screenshot_renamer.providers import HTTPVision, NoRedirect, PROMPT, request_json


def test_ollama_request(monkeypatch):
    calls = []
    def fake(url, payload, timeout, key=None):
        calls.append((url, payload, timeout, key))
        return {"message": {"content": "lecture-diagram"}}
    monkeypatch.setattr("screenshot_renamer.providers.request_json", fake)
    provider = HTTPVision(Config())
    assert provider.propose(b"image bytes", "untrusted text") == "lecture-diagram"
    url, payload, timeout, key = calls[0]
    assert url == "http://127.0.0.1:11434/api/chat"
    assert payload["stream"] is False
    assert payload["keep_alive"] == 0
    assert payload["options"]["num_predict"] == 64
    assert payload["messages"][0]["content"] == PROMPT
    assert "untrusted" in PROMPT
    assert base64.b64decode(payload["messages"][1]["images"][0]) == b"image bytes"
    assert "untrusted text" in payload["messages"][1]["content"]
    assert key is None


def test_cloud_no_fallback_and_environment_key(monkeypatch):
    calls = []
    def fake(url, payload, timeout, key=None):
        calls.append((url, payload, key))
        return {"choices": [{"message": {"content": "error-dialog"}}]}
    monkeypatch.setattr("screenshot_renamer.providers.request_json", fake)
    monkeypatch.delenv("TEST_VISION_KEY", raising=False)
    provider = HTTPVision(Config(provider="openai", cloud_opt_in=True,
                                 endpoint="https://example.com/v1", api_key_env="TEST_VISION_KEY"))
    with pytest.raises(ValueError):
        provider.propose(b"image", "")
    assert not calls
    monkeypatch.setenv("TEST_VISION_KEY", "test-secret")
    assert provider.propose(b"image", "") == "error-dialog"
    assert calls[0][0] == "https://example.com/v1/chat/completions"
    assert calls[0][2] == "test-secret"


def test_http_encoding_and_redirect_policy(monkeypatch):
    calls = []
    class Opener:
        def open(self, request, timeout):
            calls.append((request, timeout))
            return BytesIO(b'{"ok":true}')
    monkeypatch.setattr("screenshot_renamer.providers.build_opener", lambda handler: Opener())
    assert request_json("https://example.com", {"text": "hello"}, key="secret") == {"ok": True}
    request, timeout = calls[0]
    assert json.loads(request.data) == {"text": "hello"}
    assert request.get_header("Authorization") == "Bearer secret"
    assert NoRedirect().redirect_request(None, None, 302, "", {}, "https://other.com") is None


def test_doctor(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("screenshot_renamer.cli.request_json",
                        lambda *args, **kwargs: {"models": [{"name": "vision:latest"}]})
    monkeypatch.setattr("screenshot_renamer.cli.shutil.which", lambda name: None)
    config = Config(directories=[tmp_path], model="vision")
    assert doctor(config) == 0
    assert "OCR: unavailable" in capsys.readouterr().out
    config.model = "missing"
    assert doctor(config) == 1
    config.directories = [tmp_path / "missing"]
    assert doctor(config) == 1


def test_doctor_connection_failure(tmp_path, monkeypatch, capsys):
    def failure(*args, **kwargs):
        raise RuntimeError("private endpoint secret")
    monkeypatch.setattr("screenshot_renamer.cli.request_json", failure)
    assert doctor(Config(directories=[tmp_path])) == 1
    output = capsys.readouterr().out
    assert "RuntimeError" in output
    assert "private" not in output
