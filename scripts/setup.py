"""Set up Yolin, or say what's missing. It only needs Python itself, so it can run before anything is installed.

bin/yolin runs this for "yolin setup" and "yolin doctor".
"""

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = Path.home() / ".cache" / "yolin"
HOME = CACHE / "env"  # outside the plugin, so updating it doesn't remove what's installed
MADE_HERE = ROOT / ".venv"  # for working on Yolin itself
VOICES = [CACHE / "kokoro" / name for name in ("kokoro-v1.0.onnx", "voices-v1.0.bin")]
ENOUGH = 2_500_000_000  # bytes, with room to work


def environment() -> Path:
    return MADE_HERE if (MADE_HERE / "bin" / "python").exists() else HOME


def is_current(env: Path) -> bool:
    """Whether the libraries are the ones this version of Yolin needs. The list is copied when they're all in."""
    kept = env / "installed.txt"
    return env == MADE_HERE or kept.is_file() and kept.read_bytes() == (ROOT / "requirements.txt").read_bytes()


def has_browser(env: Path) -> bool:
    code = "from playwright.sync_api import sync_playwright as s\nwith s() as p: print(p.chromium.executable_path)"
    found = subprocess.run([str(env / "bin" / "python"), "-c", code], capture_output=True, text=True)
    return not found.returncode and Path(found.stdout.strip()).exists()


def look() -> list[tuple[str, bool, str]]:
    """What Yolin needs: its name, whether it's there, and what to do when it isn't."""
    env = environment()
    ready = (env / "bin" / "python").exists() and is_current(env)
    get_ffmpeg = "brew install ffmpeg" if sys.platform == "darwin" else "install it with your system's package manager"
    return [
        ("Python 3.12 or 3.13", sys.version_info[:2] in ((3, 12), (3, 13)), "brew install python@3.13" if sys.platform == "darwin" else "install it with your system's package manager"),
        ("FFmpeg", bool(shutil.which("ffmpeg") and shutil.which("ffprobe")), get_ffmpeg),
        ("Yolin's libraries", ready, "yolin setup"),
        ("Browser that draws the video", ready and has_browser(env), "yolin setup"),
        ("Voices", all(path.is_file() for path in VOICES), "yolin setup"),
    ]


def doctor() -> int:
    parts = look()
    for name, there, fix in parts:
        print(f"{'ok     ' if there else 'MISSING'}  {name}" + ("" if there else f": {fix}"))
    extra = CACHE / "own-voice" / "ready"
    said = extra.read_text() if extra.is_file() else ""
    print(f"{'ok     ' if 'speaker' in said else 'not set'}  Your own voice (optional, about 6 GB): yolin voices --setup")
    print(f"{'ok     ' if 'listener' in said else 'not set'}  Narration you record (optional, about 1 GB): yolin narration --setup")
    if sys.platform != "darwin" or platform.machine() != "arm64":
        print("\nYolin has only been tested on a Mac with Apple Silicon. Elsewhere, the text in pictures isn't checked for private details, and your own voice can't be used")
    return 0 if all(there for _, there, _ in parts) else 1


def run(what: str, command: list) -> None:
    print(f"{what}...", flush=True)
    done = subprocess.run(list(map(str, command)), capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"{what} didn't work:\n{(done.stderr or done.stdout).strip()[-1500:]}")


def setup() -> int:
    for name, there, fix in look()[:2]:
        if not there:
            sys.exit(f"{name} is needed first. Get it with: {fix}")
    env = environment()
    python = env / "bin" / "python"
    CACHE.mkdir(parents=True, exist_ok=True)
    if not is_current(env) and shutil.disk_usage(CACHE).free < ENOUGH:
        sys.exit("There isn't enough free space on the disk. Yolin needs about 2.5 GB to set up")
    if not is_current(env):
        # Made again each time, since libraries that aren't needed any more would stay
        run("Making a place for the libraries", [sys.executable, "-m", "venv", "--clear", env])
        run("Installing the libraries", [python, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", ROOT / "requirements.txt"])
        shutil.copyfile(ROOT / "requirements.txt", env / "installed.txt")
    if not has_browser(env):
        run("Downloading the browser that draws the video", [python, "-m", "playwright", "install", "chromium"])
    print("Making a short test video" + ("" if VOICES[0].is_file() else ", after downloading the voices (about 350 MB)") + "...", flush=True)
    done = subprocess.run([str(python), str(ROOT / "scripts" / "check_setup.py")], env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    return done.returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="yolin", description="Set up Yolin, or say what's missing.")
    parser.add_argument("command", choices=("setup", "doctor"))
    sys.exit({"setup": setup, "doctor": doctor}[parser.parse_args().command]())
