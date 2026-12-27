"""Check the setup by making a short test video with voice and animation.

Run from the repo root: .venv/bin/python scripts/check_setup.py
"""

import hashlib
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

FPS = 30
MIN_SECONDS = 3.0
VOICE = "af_heart"
TEXT = "Hello from Yolin. Your setup is working."
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"

# Voice files live outside the repo, so updating the plugin doesn't remove them.
MODELS = Path.home() / ".cache" / "yolin" / "kokoro"
MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
MODEL_FILES = {
    "kokoro-v1.0.onnx": "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


def get_model(name: str) -> Path:
    """Return a voice file, downloading and verifying it the first time."""
    path = MODELS / name
    if path.exists():
        return path
    MODELS.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(name + ".part")
    print(f"Downloading {name}...")
    urllib.request.urlretrieve(f"{MODEL_URL}/{name}", partial)
    with partial.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if digest != MODEL_FILES[name]:
        partial.unlink()
        sys.exit(f"{name} didn't download correctly. Please try again.")
    partial.rename(path)
    return path


def make_voice(path: Path) -> float:
    """Speak TEXT into a WAV file and return its length in seconds."""
    import soundfile as sf
    from kokoro_onnx import Kokoro

    kokoro = Kokoro(*(str(get_model(name)) for name in MODEL_FILES))
    audio, sample_rate = kokoro.create(TEXT, voice=VOICE)
    sf.write(path, audio, sample_rate)
    return len(audio) / sample_rate


def record(voice: Path, video: Path, seconds: float) -> None:
    """Step the test page frame by frame into an MP4 with the voice."""
    from playwright.sync_api import sync_playwright

    command = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-",
        "-i", str(voice),
        "-vf", "scale=out_range=tv:out_color_matrix=bt709,format=yuv420p",
        "-c:v", "libx264", "-colorspace", "bt709", "-color_primaries", "bt709",
        "-color_trc", "bt709", "-c:a", "aac", "-b:a", "192k",
        "-af", "apad", "-t", str(seconds), "-movflags", "+faststart", str(video),
    ]
    ffmpeg = subprocess.Popen(command, stdin=subprocess.PIPE)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            page.goto((ROOT / "scripts" / "check_setup.html").as_uri())
            for frame in range(round(seconds * FPS)):
                page.evaluate("t => seek(t)", frame / FPS)
                ffmpeg.stdin.write(page.screenshot(type="jpeg", quality=95))
            browser.close()
    finally:
        ffmpeg.stdin.close()
        code = ffmpeg.wait()
    if code:
        sys.exit("FFmpeg could not write the video.")


def main() -> None:
    if not shutil.which("ffmpeg"):
        sys.exit("FFmpeg is missing. Install it with: brew install ffmpeg")
    OUT.mkdir(exist_ok=True)
    voice, video = OUT / "check.wav", OUT / "check.mp4"
    seconds = max(MIN_SECONDS, make_voice(voice))
    record(voice, video, seconds)
    print(f"Setup works. Watch {video}")


if __name__ == "__main__":
    main()
