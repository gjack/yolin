"""Record the stage page frame by frame into a video file."""

import asyncio
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from yolin import YolinError, storyboard, timeline as timelines
from yolin.server import Server
from yolin.shapes import SHAPES, Shape

RESOLUTIONS = {"720p": 720, "1080p": 1080, "4k": 2160}  # the shorter side
QUALITIES = {  # x264 quality (lower is better), x264 speed, JPEG quality of each frame
    "draft": ("28", "veryfast", 80),
    "standard": ("18", "medium", 95),
    "high": ("14", "slow", 100),
}
EXACT = "flags=bicubic+accurate_rnd+full_chroma_int"  # or colors come out a little darker
CAPTIONS = ("both", "burned", "srt", "off")


@dataclass
class Options:
    theme: str | None = None  # the storyboard's theme
    shape: str | None = None  # the storyboard's shape
    resolution: str = "1080p"
    fps: int = 30
    quality: str = "standard"
    captions: str = "both"
    workers: int = 4

    def __post_init__(self):
        if self.quality == "draft":  # a quick look at the whole video
            self.resolution, self.fps = "720p", 15


async def _capture(url: str, shape: Shape, total: int, options: Options, write, report) -> None:
    """Take every frame in order, sharing the work between several browsers."""
    from playwright.async_api import Error, async_playwright

    async def open_page(browser):
        page = await browser.new_page(
            viewport={"width": shape.width, "height": shape.height},
            device_scale_factor=RESOLUTIONS[options.resolution] / 1080,
        )
        await page.goto(url)
        await page.evaluate("""async () => {
            if (!window.yolinReady) throw new Error("the page didn't load completely");
            window.yolin = await window.yolinReady;
        }""")
        return page

    async def shoot(page, frame):
        await page.evaluate("t => window.yolin.seek(t)", frame / options.fps)
        return await page.screenshot(type="jpeg", quality=QUALITIES[options.quality][2])

    async with async_playwright() as playwright:
        browsers = []
        try:
            for _ in range(min(options.workers, total)):
                browsers.append(await playwright.chromium.launch())
            pages = await asyncio.gather(*map(open_page, browsers))
            for first in range(0, total, len(pages)):
                shots = await asyncio.gather(
                    *(shoot(page, first + i) for i, page in enumerate(pages) if first + i < total)
                )
                for shot in shots:
                    await asyncio.to_thread(write, shot)
                report(min(first + len(pages), total), total)
        except Error as error:
            raise YolinError(f"The browser couldn't record the video: {error.message}") from None
        finally:
            for browser in browsers:
                await browser.close()


def render(project: Path, options: Options, report=lambda done, total: None) -> list[Path]:
    """Build the project and save it as a video. Returns the files written."""
    project = project.resolve()
    timeline = timelines.build(project)
    theme = options.theme or timeline["theme"]
    shape = options.shape or timeline["shape"]
    out = project / "out"
    out.mkdir(exist_ok=True)
    name = "_".join([project.name, theme, *([shape] if shape != "wide" else []), options.resolution])
    if options.quality == "draft":
        name += "_draft"
    elif options.fps != 30:
        name += f"_{options.fps}fps"
    video = out / f"{name}.mp4"
    partial = out / f"{name}.part.mp4"
    burned = options.captions in ("both", "burned")
    crf, preset, _ = QUALITIES[options.quality]
    command = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(options.fps), "-i", "-",
        "-i", str(project / "cache" / "audio.wav"),
        # JPEG frames use older color rules than HD video, so convert them explicitly.
        "-vf", f"scale=in_range=pc:in_color_matrix=bt601:out_range=tv:out_color_matrix=bt709:{EXACT},format=yuv420p",
        "-c:v", "libx264", "-crf", crf, "-preset", preset,
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-t", f"{timeline['duration']:.6f}", "-movflags", "+faststart", str(partial),
    ]
    server = Server(project)
    server.start()
    try:
        ffmpeg = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError:
        server.shutdown()
        raise YolinError("FFmpeg is missing. Install it with: brew install ffmpeg") from None
    url = f"{server.url}/runtime/stage.html?theme={theme}&shape={shape}&captions={int(burned)}"
    try:
        asyncio.run(_capture(
            url, SHAPES[shape], round(timeline["duration"] * options.fps), options,
            ffmpeg.stdin.write, report
        ))
        _, errors = ffmpeg.communicate()
        if ffmpeg.returncode:
            raise YolinError(f"FFmpeg couldn't write the video:\n{errors.decode()[-1500:]}")
        partial.replace(video)
    except BrokenPipeError:
        raise YolinError(f"FFmpeg stopped early:\n{ffmpeg.stderr.read().decode()[-1500:]}") from None
    finally:
        if ffmpeg.poll() is None:
            ffmpeg.kill()
            ffmpeg.wait()
        partial.unlink(missing_ok=True)
        server.shutdown()
        server.server_close()

    # What yolin review needs to know about it
    (project / "cache" / "saved.json").write_text(json.dumps({
        "video": str(video.relative_to(project)), "theme": theme, "shape": shape, "captions": burned,
        "fps": options.fps, "private": storyboard.load(project).private, "timeline": timeline}))
    files = [video]
    if options.captions in ("both", "srt"):
        srt = out / f"{project.name}.srt"
        srt.write_text(timelines.to_srt(timeline))
        files.append(srt)
    return files
