"""The yolin command."""

import argparse
import sys
import threading
import time
from pathlib import Path

from yolin import YolinError, script, storyboard
from yolin.shapes import SHAPES


def check(args) -> None:
    board = storyboard.load(args.project)
    storyboard.check_style(args.project)
    board.prepare(args.project.resolve())
    count = sum(len(scene.sentences) for scene in board.scenes)
    print(f"'{board.title}' is valid: {len(board.scenes)} scenes, {count} sentences")
    for line in script.compare(args.project):
        print(line)


def read_script(args) -> None:
    print("\n".join(script.describe(args.project)))


def inspect(args) -> None:
    from yolin import inspect

    project = args.project.resolve()
    if bool(args.file) != bool(args.at):
        raise YolinError("--file and --at go together")
    if args.file:
        for picture in inspect.closely(project, args.file, args.at):
            print(f"Saved {picture}")
        return
    for path in inspect.files(project):
        print("\n".join(inspect.describe(project, path)), flush=True)


def preview(args) -> None:
    from yolin.server import Server

    try:
        server = Server(args.project, args.port)
    except OSError:
        raise YolinError(f"Port {args.port} is in use. Choose another with --port") from None
    stop = threading.Event()
    server.start()
    print(f"Preview: {server.url} (press Control-C to stop)", flush=True)
    try:
        server.watch(stop)
    except KeyboardInterrupt:
        print()


def frames(args) -> None:
    from yolin import frames

    themes = [args.theme] if args.theme else list(storyboard.THEMES)
    for sheet in frames.take(args.project, themes, args.scene, args.at, args.shape):
        print(f"Saved {sheet}")


def render(args) -> None:
    from yolin import record

    options = record.Options(theme=args.theme, shape=args.shape, resolution=args.resolution,
                             fps=args.fps, quality=args.quality, captions=args.captions,
                             format=args.format, scene=args.scene, start=args.start, end=args.end)
    started = time.time()

    def report(done, total):
        if sys.stdout.isatty():
            print(f"\rRecording {done * 100 // total}%", end="", flush=True)

    files = record.render(args.project, options, report)
    if sys.stdout.isatty():
        print("\r", end="")
    print(f"Saved in {time.time() - started:.0f} seconds:")
    for file in files:
        size = file.stat().st_size / 1e6
        print(f"  {file}" + (f" ({size:.1f} MB)" if size >= 0.1 else ""))
    if not args.check:
        return
    if record.reviewable(args.project, files[0]):
        review(args)
    else:
        print("Only whole videos with sound and a background are checked, so look through this one yourself")


def review(args) -> None:
    from yolin import review

    print("\n".join(review.run(args.project)))


def publish(args) -> None:
    from yolin import publish

    files, notes = publish.run(args.project, args.theme, args.shape)
    for file in files:
        print(f"Saved {file}")
    if notes:
        print("Before you post it:")
        for note in notes:
            print(f"  {note}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="yolin", description="Make narrated, animated videos.")
    commands = parser.add_subparsers(required=True, metavar="command")

    def command(name, run, help):
        sub = commands.add_parser(name, help=help, description=help)
        sub.add_argument("project", type=Path, help="the folder that holds the video's files")
        sub.set_defaults(run=run)
        return sub

    see = command("inspect", inspect, "Look through the inputs, with pictures of what happens in each clip")
    see.add_argument("--file", help="look closely at one clip, such as inputs/demo.mov")
    see.add_argument("--at", type=float, nargs="+", metavar="SECONDS", help="the moments to look at")
    command("script", read_script, "Estimate the script's length, and compare it with the storyboard")
    command("check", check, "Check the storyboard for mistakes")
    command("preview", preview, "Open a live preview that updates as you edit").add_argument(
        "--port", type=int, default=8765)
    look = command("frames", frames, "Save pictures of the scenes, to check them")
    look.add_argument("--scene", help="look closely at one scene, after each cue and at its end")
    look.add_argument("--at", type=float, nargs="+", metavar="SECONDS", help="choose the moments")
    look.add_argument("--theme", choices=storyboard.THEMES, help="default: all of them")
    look.add_argument("--shape", choices=SHAPES, help="default: the storyboard's shape")
    save = command("render", render, "Save as a video")
    save.add_argument("--theme", choices=storyboard.THEMES, help="default: the storyboard's theme")
    save.add_argument("--shape", choices=SHAPES, help="default: the storyboard's shape")
    save.add_argument("--resolution", choices=("540p", "720p", "1080p", "4k"), help="default: 1080p, or 540p for a GIF")
    save.add_argument("--fps", type=int, choices=(15, 30, 60), help="default: 30, or 15 for a GIF")
    save.add_argument("--format", choices=("mp4", "hevc", "webm", "gif", "mov"), default="mp4",
                      help="mp4 plays everywhere, hevc is smaller, webm is for web pages, gif is silent, "
                           "and mov has a clear background, for video editors")
    save.add_argument("--scene", help="save only this scene")
    save.add_argument("--from", dest="start", type=float, metavar="SECONDS", help="save only a part, from here")
    save.add_argument("--to", dest="end", type=float, metavar="SECONDS", help="and up to here")
    save.add_argument("--quality", choices=("draft", "standard", "high"), default="standard",
                      help="draft is a quick check at 720p and 15 fps")
    save.add_argument("--captions", choices=("both", "burned", "srt", "off"), default="both",
                      help="in the picture, in a separate .srt file, both or off")
    save.add_argument("--no-check", dest="check", action="store_false", help="don't check the video afterwards")
    command("review", review, "Check the last saved video for cut-off text, private details and timing")
    post = command("publish", publish, "Make the thumbnail, description and transcript to post with the video")
    post.add_argument("--theme", choices=storyboard.THEMES, help="for the thumbnail. Default: the storyboard's theme")
    post.add_argument("--shape", choices=SHAPES, help="for the thumbnail. Default: the storyboard's shape")
    args = parser.parse_args()
    try:
        args.run(args)
    except YolinError as error:
        sys.exit(str(error))
