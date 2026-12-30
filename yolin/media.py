"""Prepare screenshots, GIFs and recordings for use in scenes."""

import hashlib
import json
import math
import subprocess
from pathlib import Path

from yolin import YolinError

IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
SOUNDS = {".mp3", ".m4a", ".aac", ".wav", ".aif", ".aiff", ".flac", ".ogg", ".opus"}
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
    out = run(["ffprobe", "-v", "error", "-show_entries",
               "stream=codec_type,width,height:stream_side_data=rotation:format=duration", "-of", "json", str(path)])
    data = json.loads(out)
    streams = data.get("streams", [])
    picture = next((s for s in streams if s["codec_type"] == "video"), None)
    if not picture or not picture.get("width") or not picture.get("height"):  # a damaged one has no size
        raise YolinError(f"{path.name} has no picture that can be read")
    width, height = picture["width"], picture["height"]
    # Phones store upright recordings sideways, with a note to turn them.
    if any(round(side.get("rotation", 0)) % 180 for side in picture.get("side_data_list", [])):
        width, height = height, width
    return {"width": width, "height": height, "duration": float(data.get("format", {}).get("duration", 0)),
            "sound": any(s["codec_type"] == "audio" for s in streams)}


def about_sound(path: Path) -> dict:
    """How long a sound file is, and what it says about itself."""
    data = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                           "stream=codec_type:stream_tags:format=duration:format_tags", "-of", "json", str(path)]))
    if not data.get("streams"):
        raise YolinError(f"{path.name} has no sound that can be read")
    tags = {**data["streams"][0].get("tags", {}), **data.get("format", {}).get("tags", {})}
    tags = {key.lower(): value for key, value in tags.items()}
    return {"duration": float(data["format"].get("duration", 0)),
            **{key: tags[key] for key in ("title", "artist", "copyright", "license") if tags.get(key)}}


def cover(boxes: list[dict], width: int, height: int) -> str:
    """The FFmpeg filter that blurs parts of a picture, given as fractions of it.

    Each part is averaged into patches larger than a few letters, then smoothed. The
    detail is gone, so sharpening the video can't bring it back.
    """
    steps, last = ["[0:v]format=gbrap[v0]"], "v0"
    for n, box in enumerate(boxes, 1):
        x, y = math.floor(box["x"] * width), math.floor(box["y"] * height)
        w = min(width, math.ceil((box["x"] + box["width"]) * width)) - x
        h = min(height, math.ceil((box["y"] + box["height"]) * height)) - y
        patch = min(max(24, min(w, h)), max(48, width / 40))
        small = f"{max(1, round(w / patch))}:{max(1, round(h / patch))}"
        start, end = box.get("from") or 0, box.get("to")
        shown = f":enable='gte(t,{start})" + (f"*lte(t,{end})'" if end is not None else "'")
        steps += [f"[{last}]split[a{n}][b{n}]",
                  f"[b{n}]crop={w}:{h}:{x}:{y}:exact=1,scale={small}:flags=area,"
                  f"scale={w}:{h}:flags=bilinear[c{n}]",
                  f"[a{n}][c{n}]overlay={x}:{y}:format=gbrp{shown if start or end is not None else ''}[v{n}]"]
        last = f"v{n}"
    return ";".join(steps) + f";[{last}]"


def find(project: Path, name: str) -> Path:
    path = (project / name).resolve()
    if not path.is_relative_to(project / "inputs"):
        raise YolinError(f"'{name}' must be inside the project's inputs folder")
    if not path.is_file():
        raise YolinError(f"Can't find '{name}' in {project}")
    return path


def prepare(project: Path, name: str, blur: dict[Path, list[dict]] | None = None) -> dict:
    """Return where the page can load a file from, with its size and length.

    A file with parts to blur is replaced by a copy, so the page never gets the original.
    Clips become WebM at a constant frame rate with frequent keyframes. The
    recorder's browser can play WebM, and it can land on an exact frame.
    """
    path = find(project, name)
    boxes = (blur or {}).get(path, [])
    kind = path.suffix.lower()
    stat = path.stat()
    key = f"{path.name}|{stat.st_size}|{stat.st_mtime_ns}|1" + (json.dumps(boxes) if boxes else "")
    copy = project / "cache" / "media" / hashlib.sha256(key.encode()).hexdigest()[:20]
    copy.parent.mkdir(parents=True, exist_ok=True)
    if kind in IMAGES:
        info = probe(path)
        if any(box.get("from") or box.get("to") for box in boxes):
            raise YolinError(f"'{name}' is a picture, so its blur can't have a from or to time")
        if boxes:
            path = copy.with_suffix(".png")
            if not path.exists():
                partial = copy.with_suffix(".part.png")
                run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(find(project, name)),
                     "-filter_complex", cover(boxes, info["width"], info["height"]) + "format=rgba[out]",
                     "-map", "[out]", "-frames:v", "1", str(partial)])
                partial.rename(path)
        return {"kind": "image", "src": f"/project/{path.relative_to(project)}",
                "width": info["width"], "height": info["height"]}
    if kind not in VIDEOS:
        raise YolinError(f"'{name}' isn't a supported file ({', '.join(sorted(IMAGES | VIDEOS))})")

    clip = copy.with_suffix(".webm")
    if not clip.exists():
        source = probe(path)
        covered = cover(boxes, source["width"], source["height"]) if boxes else "[0:v]"
        partial = clip.with_suffix(".part.webm")
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-an",
             "-filter_complex", f"{covered}fps={CLIP_FPS},scale='min(1920,iw)':-2:flags=lanczos,format=yuv420p[out]",
             "-map", "[out]",
             "-c:v", "libvpx-vp9", "-crf", "20", "-b:v", "0", "-g", "15",
             "-row-mt", "1", "-deadline", "good", "-cpu-used", "4", str(partial)])
        partial.rename(clip)
    info = probe(clip)
    return {"kind": "video", "src": f"/project/{clip.relative_to(project)}",
            "width": info["width"], "height": info["height"],
            "duration": info["duration"], "fps": CLIP_FPS}
