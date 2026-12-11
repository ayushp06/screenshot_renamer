"""The same binary opens setup without arguments and runs the CLI with arguments."""
import os
import sys


def main():
    if not sys.argv[1:] or sys.argv[1:] == ["setup"]:
        from .installer import gui
        return gui()
    if sys.argv[1:] == ["--self-test-gui"]:
        from .installer import gui
        return gui(test=True)
    if sys.argv[1:] == ["--serve-ollama"]:
        from .installer import serve
        return serve()
    if sys.argv[1:] == ["--self-test"]:
        from .self_test import run
        return run()
    # Finder and windowed Windows builds have no terminal stream.
    if sys.stderr is None or (getattr(sys, "frozen", False) and "watch" in sys.argv[1:]):
        from .installer import app_dir
        folder = app_dir() / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        sys.stderr = (folder / "watcher.log").open("a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    from .cli import main as cli_main
    return cli_main()


if __name__ == "__main__":
    sys.exit(main())
