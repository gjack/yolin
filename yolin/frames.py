"""Pictures of a video's scenes, to check them without watching it all."""

from pathlib import Path

from yolin import YolinError, media, timeline as timelines
from yolin.server import Server

WIDTH = 960  # of each picture
SETTLE = 0.9  # how long after a cue its animation has mostly finished


def moments(scene: dict) -> list[float]:
    """After each cue, and just before the scene ends."""
    end = scene["end"] - 0.6
    after_cues = [s["cueTime"] + SETTLE for s in scene["sentences"] if s["cue"]]
    return [round(t, 2) for t in (*sorted(t for t in after_cues if t < end - 0.5), end)]


def take(project: Path, themes: list[str], scene_id: str | None = None,
         at: list[float] | None = None) -> list[Path]:
    """Save a sheet of pictures for each theme: every scene, one scene closely, or chosen times."""
    from playwright.sync_api import Error, sync_playwright

    project = project.resolve()
    timeline = timelines.build(project)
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
                page = browser.new_page(viewport={"width": 1920, "height": 1080},
                                        device_scale_factor=WIDTH / 1920)
                page.goto(f"{server.url}/runtime/stage.html?theme={theme}")
                page.evaluate("async () => { window.yolin = await window.yolinReady; }")

                def shoot(t):
                    page.evaluate("t => window.yolin.seek(t)", t)
                    return page.screenshot(type="png")

                shots = [shoot(t) for t in times]
                # The same moments again, backwards. A scene that remembers what it showed
                # before would come out differently, and so would the saved video.
                for t, shot in reversed(list(zip(times, shots))):
                    if shoot(t) != shot:
                        name = next(s["id"] for s in reversed(timeline["scenes"]) if t >= s["start"])
                        raise YolinError(f"Scene '{name}' looks different the second time it shows {t} s. "
                                         "Everything in it must depend only on the time.")
                sheets.append(sheet(folder, f"{scene_id or 'all'}_{theme}", shots))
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


def sheet(folder: Path, name: str, shots: list[bytes]) -> Path:
    """Put pictures side by side in one file, in reading order."""
    parts = []
    for n, shot in enumerate(shots):
        parts.append(folder / f"{name}.{n:03}.part.png")
        parts[-1].write_bytes(shot)
    columns = min(len(shots), 3 if len(shots) > 4 else 2)
    rows = -(-len(shots) // columns)
    path = folder / f"{name}.png"
    try:
        media.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(folder / f"{name}.%03d.part.png"),
                   "-vf", f"tile={columns}x{rows}:padding=12:color=gray", "-frames:v", "1", str(path)])
    finally:
        for part in parts:
            part.unlink()
    return path
