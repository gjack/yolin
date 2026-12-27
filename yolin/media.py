"""Prepare screenshots, GIFs and recordings for use in scenes."""

import hashlib
import json
import subprocess
from pathlib import Path

from yolin import YolinError

IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
VIDEOS = {".gif", ".mov", ".mp4", ".m4v", ".webm"}
CLIP_FPS = 30


def run(command: list[str]) -> str:
    try:
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout
    except FileNotFoundError:
        raise YolinError(f"{command[0]} is missing. Install it with: brew install ffmpeg") from None
    except subprocess.CalledProcessError as error:
        raise YolinError(f"{command[0]} failed:\n{error.stderr.strip()[-1500:]}") from None


def probe(path: Path) -> dict:
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height:format=duration", "-of", "json", str(path)])
    data = json.loads(out)
    if not data.get("streams"):
        raise YolinError(f"{path.name} has no picture that can be read")
    return {**data["streams"][0], "duration": float(data.get("format", {}).get("duration", 0))}


def prepare(project: Path, name: str) -> dict:
    """Return where the page can load a file from, with its size and length.

    Clips become WebM at a constant frame rate with frequent keyframes. The
    recorder's browser can play WebM, and it can land on an exact frame.
    """
    path = (project / name).resolve()
    if not path.is_relative_to(project / "inputs"):
        raise YolinError(f"'{name}' must be inside the project's inputs folder")
    if not path.is_file():
        raise YolinError(f"Can't find '{name}' in {project}")
    kind = path.suffix.lower()
    if kind in IMAGES:
        info = probe(path)
        return {"kind": "image", "src": f"/project/{path.relative_to(project)}",
                "width": info["width"], "height": info["height"]}
    if kind not in VIDEOS:
        raise YolinError(f"'{name}' isn't a supported file ({', '.join(sorted(IMAGES | VIDEOS))})")

    stat = path.stat()
    key = f"{path.name}|{stat.st_size}|{stat.st_mtime_ns}|1"
    clip = project / "cache" / "media" / f"{hashlib.sha256(key.encode()).hexdigest()[:20]}.webm"
    if not clip.exists():
        clip.parent.mkdir(parents=True, exist_ok=True)
        partial = clip.with_suffix(".part.webm")
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-an",
             "-vf", f"fps={CLIP_FPS},scale='min(1920,iw)':-2:flags=lanczos,format=yuv420p",
             "-c:v", "libvpx-vp9", "-crf", "20", "-b:v", "0", "-g", "15",
             "-row-mt", "1", "-deadline", "good", "-cpu-used", "4", str(partial)])
        partial.rename(clip)
    info = probe(clip)
    return {"kind": "video", "src": f"/project/{clip.relative_to(project)}",
            "width": info["width"], "height": info["height"],
            "duration": info["duration"], "fps": CLIP_FPS}
