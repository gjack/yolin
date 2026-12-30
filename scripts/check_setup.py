"""Check the setup by making a short test video with voice and animation.

The last step of: yolin setup
"""

import shutil
import subprocess
import sys
from pathlib import Path

import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from yolin import voice as voices  # noqa: E402

FPS = 30
MIN_SECONDS = 3.0
TEXT = "Hello from Yolin. Your setup is working."
OUT = Path.home() / ".cache" / "yolin" / "check"  # not in the plugin, which can be replaced by an update


def make_voice(path: Path) -> float:
    """Speak TEXT into a WAV file and return its length in seconds."""
    audio = voices.synthesize(TEXT, "af_heart", 1.0)
    sf.write(path, audio, voices.RATE)
    return len(audio) / voices.RATE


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
    OUT.mkdir(parents=True, exist_ok=True)
    voice, video = OUT / "check.wav", OUT / "check.mp4"
    seconds = max(MIN_SECONDS, make_voice(voice))
    record(voice, video, seconds)
    print(f"Setup works. Watch {video}")


if __name__ == "__main__":
    main()
