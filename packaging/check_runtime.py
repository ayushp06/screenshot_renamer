"""Check the exact official archive used by setup, without downloading any model."""
from pathlib import Path
import subprocess
import tempfile

from screenshot_renamer.installer import install_runtime, runtime_executable, child_env

with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    install_runtime(root, print)
    subprocess.run([str(runtime_executable(root)), "--version"],
                   env=child_env(root), check=True, timeout=30)
print("Official Ollama archive downloaded, verified, extracted and launched.")
