"""Record the stage page frame by frame into a video file."""

import asyncio
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import soundfile as sf

from yolin import YolinError, media, storyboard, timeline as timelines
from yolin.server import Server
from yolin.shapes import SHAPES, Shape

RESOLUTIONS = {"540p": 540, "720p": 720, "1080p": 1080, "4k": 2160}  # the shorter side
QUALITIES = {  # x264 quality (lower is better), x264 speed, JPEG quality of each frame
    "draft": ("28", "veryfast", 80),
    "standard": ("18", "medium", 95),
    "high": ("14", "slow", 100),
}
EXACT = "flags=bicubic+accurate_rnd+full_chroma_int"  # or colors come out a little darker
FORMATS = {  # the file's ending
    "mp4": "mp4",  # H.264, which plays everywhere
    "hevc": "mp4",  # smaller, for newer devices
    "webm": "webm",  # for web pages
    "gif": "gif",  # silent, and plays by itself
    "mov": "mov",  # ProRes with a clear background, for video editors
}
CAPTIONS = ("both", "burned", "srt", "off")


@dataclass
class Options:
    theme: str | None = None  # the storyboard's theme
    shape: str | None = None  # the storyboard's shape
    resolution: str | None = None  # 1080p, or 540p for a GIF and 720p for a draft
    fps: int | None = None  # 30, or 15 for a GIF or a draft
    quality: str = "standard"
    captions: str = "both"
    format: str = "mp4"
    music: str = "on"  # or quieter, or off
    scene: str | None = None  # save only this scene
    start: float | None = None  # or only a part, in seconds
    end: float | None = None
    name: str | None = None  # the preset's, which goes in the file's name
    workers: int = 4

    def __post_init__(self):
        gif = self.format == "gif"
        draft = self.quality == "draft"  # a quick look at the whole video
        self.resolution = self.resolution or ("540p" if gif else "720p" if draft else "1080p")
        self.fps = self.fps or (15 if gif or draft else 30)
        if gif and self.fps > 30:
            raise YolinError("A GIF can't have more than 30 frames a second")
        if self.scene and (self.start is not None or self.end is not None):
            raise YolinError("Choose a scene or a part from one time to another, not both")

    def part(self, timeline: dict) -> tuple[float, float]:
        """Where to start and end, on whole frames."""
        start, end = self.start or 0.0, timeline["duration"] if self.end is None else self.end
        if self.scene:
            chosen = next((s for s in timeline["scenes"] if s["id"] == self.scene), None)
            if not chosen:
                raise YolinError(f"There's no scene called '{self.scene}'")
            start, end = chosen["start"], chosen["end"]
        if not 0 <= start < end <= timeline["duration"] + 0.05:
            raise YolinError(f"Choose a part between 0 and {timeline['duration']:.1f} seconds that ends after it starts")
        first, last = round(start * self.fps), round(min(end, timeline["duration"]) * self.fps)
        if first == last:
            raise YolinError("That part is too short to save")
        return first / self.fps, last / self.fps

    def whole(self, timeline: dict) -> bool:
        return self.part(timeline) == (0, round(timeline["duration"] * self.fps) / self.fps)


def encoder(options: Options, audio: Path, start: float, end: float, output: Path) -> list[str]:
    """The FFmpeg command that turns the pictures it's given, and the soundtrack, into a file."""
    clear = options.format == "mov"
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "png" if clear else "mjpeg",
               "-framerate", str(options.fps), "-i", "-"]
    # Browser pictures use other color rules than HD video, so convert them explicitly.
    source = "" if clear else "in_range=pc:in_color_matrix=bt601:"
    if options.format == "gif":  # to_gif makes the GIF from this
        return [*command, "-vf", f"scale={source}{EXACT},format=rgb24", "-c:v", "ffv1", str(output)]
    pixels = "yuva444p10le" if clear else "yuv420p"
    picture = ["-vf", f"scale={source}out_range=tv:out_color_matrix=bt709:{EXACT},format={pixels}",
               "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    command += ["-ss", f"{start:.6f}", "-i", str(audio)]
    if start > 0 or end - start < audio_length(audio) - 0.1:  # the music doesn't start or stop here by itself
        length = end - start
        fade = min(0.3, length / 4)
        command += ["-af", f"afade=in:d={fade:.3f},afade=out:st={length - fade:.3f}:d={fade:.3f}"]
    level, x264, _ = QUALITIES[options.quality]
    at = list(QUALITIES).index(options.quality)
    codec = {
        "mp4": ["-c:v", "libx264", "-crf", level, "-preset", x264],
        "hevc": ["-c:v", "libx265", "-crf", ("30", "21", "17")[at], "-preset", ("veryfast", "medium", "medium")[at],
                 "-tag:v", "hvc1", "-x265-params", "log-level=error"],  # Apple's players need that tag
        "webm": ["-c:v", "libvpx-vp9", "-crf", ("40", "28", "20")[at], "-b:v", "0", "-row-mt", "1",
                 "-deadline", "good", "-cpu-used", ("5", "3", "2")[at]],
        "mov": ["-c:v", "prores_ks", "-profile:v", "4444", "-vendor", "apl0"],
    }[options.format]
    sound = {"webm": ["-c:a", "libopus", "-b:a", "160k"], "mov": ["-c:a", "pcm_s16le"]}.get(
        options.format, ["-c:a", "aac", "-b:a", "192k"])
    faststart = [] if options.format == "webm" else ["-movflags", "+faststart"]
    return [*command, *picture, *codec, *sound, "-ar", "48000", "-t", f"{end - start:.6f}", *faststart, str(output)]


def audio_length(path: Path) -> float:
    return sf.info(path).duration


def to_gif(source: Path, output: Path) -> None:
    """Choose the best 256 colors for the whole clip, then draw it with them."""
    palette = output.with_suffix(".palette.png")
    try:
        media.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), "-vf", "palettegen=stats_mode=full",
                   "-update", "1", "-frames:v", "1", str(palette)])
        media.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), "-i", str(palette), "-lavfi",
                   "paletteuse=dither=sierra2_4a:diff_mode=rectangle", "-loop", "0",
                   "-final_delay", "150", str(output)])  # hold the end before it starts again
    finally:
        palette.unlink(missing_ok=True)


async def _capture(url: str, shape: Shape, frames: list[int], options: Options, write, report) -> None:
    """Take every frame in order, sharing the work between several browsers."""
    from playwright.async_api import Error, async_playwright

    total = len(frames)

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
        if options.format == "mov":
            return await page.screenshot(type="png", omit_background=True)
        return await page.screenshot(type="jpeg", quality=QUALITIES[options.quality][2])

    async with async_playwright() as playwright:
        browsers = []
        try:
            for _ in range(min(options.workers, total)):
                browsers.append(await playwright.chromium.launch())
            pages = await asyncio.gather(*map(open_page, browsers))
            for first in range(0, total, len(pages)):
                shots = await asyncio.gather(
                    *(shoot(page, frame) for page, frame in zip(pages, frames[first:first + len(pages)]))
                )
                for shot in shots:
                    await asyncio.to_thread(write, shot)
                report(min(first + len(pages), total), total)
        except Error as error:
            raise YolinError(f"The browser couldn't record the video: {error.message}") from None
        finally:
            for browser in browsers:
                await browser.close()


def can_review(options: Options, whole: bool) -> bool:
    """Only whole videos with sound and a background can be checked."""
    return whole and options.format not in ("gif", "mov")


def reviewable(project: Path, video: Path) -> bool:
    """Whether a file is the one that yolin review would check."""
    saved = project.resolve() / "cache" / "saved.json"
    return saved.is_file() and project.resolve() / json.loads(saved.read_text())["video"] == video


def render(project: Path, options: Options, report=lambda done, total: None) -> list[Path]:
    """Build the project and save it as a video. Returns the files written."""
    project = project.resolve()
    timeline = timelines.build(project, music_level=options.music)
    sound = f"cache/{timelines.sound_file(options.music)}"
    start, end = options.part(timeline)
    whole = options.whole(timeline)
    theme = options.theme or timeline["theme"]
    shape = options.shape or timeline["shape"]
    out = project / "out"
    out.mkdir(exist_ok=True)
    name = "_".join([project.name, theme, *([shape] if shape != "wide" else []), options.resolution])
    if options.scene:
        name += f"_{options.scene}"
    elif not whole:
        name += f"_{start:g}-{end:g}s"
    if options.format == "hevc":
        name += "_hevc"
    if options.format == "gif":
        pass
    elif options.quality == "draft":
        name += "_draft"
    elif options.fps != 30:
        name += f"_{options.fps}fps"
    if options.music != "on" and options.format != "gif":
        name += "_no-music" if options.music == "off" else "_quiet-music"
    if options.name:  # two presets can differ in something that the name doesn't show
        name += f"_{options.name}"
    video = out / f"{name}.{FORMATS[options.format]}"
    partial = out / f"{name}.part.{'mkv' if options.format == 'gif' else video.suffix[1:]}"
    burned = options.captions in ("both", "burned")
    command = encoder(options, project / sound, start, end, partial)
    frames = list(range(round(start * options.fps), round(end * options.fps)))
    if options.format == "gif":
        # Where a GIF doesn't play by itself, people see its first picture, so show how it ends.
        # When it starts again, that's what was showing anyway.
        frames.insert(0, frames[-1])
    server = Server(project)
    server.start()
    try:
        ffmpeg = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError:
        server.shutdown()
        raise YolinError("FFmpeg is missing. Install it with: brew install ffmpeg") from None
    url = f"{server.url}/runtime/stage.html?theme={theme}&shape={shape}&captions={int(burned)}"
    url += f"&only={options.scene}" * bool(options.scene) + "&clear=1" * (options.format == "mov")
    try:
        asyncio.run(_capture(
            url, SHAPES[shape], frames, options,
            ffmpeg.stdin.write, report
        ))
        _, errors = ffmpeg.communicate()
        if ffmpeg.returncode:
            raise YolinError(f"FFmpeg couldn't write the video:\n{errors.decode()[-1500:]}")
        if options.format == "gif":
            to_gif(partial, video)
        else:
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

    if can_review(options, whole):  # what yolin review needs to know about it
        (project / "cache" / "saved.json").write_text(json.dumps({
            "video": str(video.relative_to(project)), "theme": theme, "shape": shape, "captions": burned, "sound": sound,
            "fps": options.fps, "private": storyboard.load(project).private, "timeline": timeline}))
    files = [video]
    if options.captions in ("both", "srt") and options.format != "gif":
        srt = out / (f"{project.name}.srt" if whole else f"{name}.srt")
        srt.write_text(timelines.to_srt(timeline, start, end))
        files.append(srt)
    return files
