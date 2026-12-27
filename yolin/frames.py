"""Pictures of a video's scenes, to check them without watching it all."""

import subprocess
from pathlib import Path

import numpy as np

from yolin import YolinError, media, timeline as timelines
from yolin.server import Server
from yolin.shapes import SHAPES

SCALE = 0.5  # of each picture, compared with a 1080p video
SETTLE = 0.9  # how long after a cue its animation has mostly finished


def moments(scene: dict) -> list[float]:
    """Halfway in, if it does more than fade, then after each cue and just before the scene ends."""
    end = scene["end"] - 0.6
    after_cues = [s["cueTime"] + SETTLE for s in scene["sentences"] if s["cue"]]
    after_cues += [e["at"] + SETTLE for e in scene["effects"] if e["at"]]
    coming = [scene["start"] + 0.35] if scene["start"] and scene["transition"] not in ("fade", "cut") else []
    return [round(t, 2) for t in (*coming, *sorted(t for t in set(after_cues) if t < end - 0.5), end)]


def pixels(shot: bytes) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "-", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         input=shot, check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(int)


def looks_different(first: bytes, second: bytes) -> bool:
    """Whether anyone could see a difference between two pictures of the same size.

    The browser draws a picture in tiles, and where they meet, a few pixels can come out
    differently from one time to the next. Nobody would see that, so it doesn't count.
    """
    if first == second:
        return False
    change = np.abs(pixels(first) - pixels(second)).max(axis=1)
    return bool((change > 40).sum() > 5 or (change > 2).mean() > 0.01)


def take(project: Path, themes: list[str], scene_id: str | None = None,
         at: list[float] | None = None, shape: str | None = None) -> list[Path]:
    """Save a sheet of pictures for each theme: every scene, one scene closely, or chosen times."""
    from playwright.sync_api import Error, sync_playwright

    project = project.resolve()
    timeline = timelines.build(project)
    shape = shape or timeline["shape"]
    size = SHAPES[shape]
    scenes = [s for s in timeline["scenes"] if scene_id in (None, s["id"])]
    if not scenes:
        raise YolinError(f"There's no scene called '{scene_id}'")
    if at:
        times = [min(max(0.0, t), timeline["duration"]) for t in at]
    elif scene_id:
        times = moments(scenes[0])
    else:
        times = [moments(scene)[-1] for scene in scenes]

    folder = project / "out" / "frames"
    folder.mkdir(parents=True, exist_ok=True)
    server = Server(project)
    server.start()
    sheets = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            for theme in themes:
                page = browser.new_page(viewport={"width": size.width, "height": size.height},
                                        device_scale_factor=SCALE)
                page.goto(f"{server.url}/runtime/stage.html?theme={theme}&shape={shape}")
                page.evaluate("async () => { window.yolin = await window.yolinReady; }")

                def shoot(t):
                    page.evaluate("t => window.yolin.seek(t)", t)
                    return page.screenshot(type="png")

                if theme == themes[0]:
                    for note in page.evaluate("window.yolin.notes"):
                        print(note)
                shots = [shoot(t) for t in times]
                # The same moments again, backwards. A scene that remembers what it showed
                # before would come out differently, and so would the saved video.
                for t, shot in reversed(list(zip(times, shots))):
                    if looks_different(shot, shoot(t)):
                        name = next(s["id"] for s in reversed(timeline["scenes"]) if t >= s["start"])
                        raise YolinError(f"Scene '{name}' looks different the second time it shows {t} s. "
                                         "Everything in it must depend only on the time.")
                name = "_".join([scene_id or "all", theme, *([shape] if shape != "wide" else [])])
                sheets.append(sheet(folder, name, shots, 3 if shape == "wide" else 6))
                page.close()
            browser.close()
    except Error as error:
        raise YolinError(f"The browser couldn't show the video: {error.message}") from None
    finally:
        server.shutdown()
        server.server_close()
    for n, t in enumerate(times, 1):
        name = next(s["id"] for s in reversed(timeline["scenes"]) if t >= s["start"])
        print(f"  {n}. {t:.2f} s, {name}")
    return sheets


def sheet(folder: Path, name: str, shots: list[bytes], widest: int) -> Path:
    """Put pictures side by side in one file, in reading order."""
    parts = []
    for n, shot in enumerate(shots):
        parts.append(folder / f"{name}.{n:03}.part.png")
        parts[-1].write_bytes(shot)
    columns = min(len(shots), 2 if widest == 3 and len(shots) == 4 else widest)
    rows = -(-len(shots) // columns)
    path = folder / f"{name}.png"
    try:
        media.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(folder / f"{name}.%03d.part.png"),
                   "-vf", f"tile={columns}x{rows}:padding=12:color=gray", "-frames:v", "1", str(path)])
    finally:
        for part in parts:
            part.unlink()
    return path
