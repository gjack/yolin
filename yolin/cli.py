"""The yolin command."""

import argparse
import sys
import threading
import time
import webbrowser
from pathlib import Path

from yolin import YolinError, script, storyboard, themes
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
    from yolin import save
    from yolin.server import Server

    server = None
    for port in [args.port] if args.port else range(8765, 8785):  # there can be other previews open
        try:
            server = Server(args.project, port)
            break
        except OSError:
            continue
    if not server:
        raise YolinError(f"Port {args.port} is in use. Choose another with --port" if args.port else "Too many previews are open. Close one first")
    server.saver = save.Saver(server.project, server.busy)
    server.saver.voices.address = f"http://localhost:{server.server_port}"
    stop = threading.Event()
    server.start()
    print(f"Preview: {server.url} (press Control-C to stop)", flush=True)
    if args.open and not webbrowser.open(server.url):
        print("Your browser couldn't be opened. Copy the address into it", flush=True)
    try:
        server.watch(stop)
    except KeyboardInterrupt:
        print()
    finally:
        server.saver.finish()


def frames(args) -> None:
    from yolin import frames

    chosen = [args.theme] if args.theme else list(dict.fromkeys([*themes.BUILT_IN, storyboard.load(args.project).theme]))
    for sheet in frames.take(args.project, chosen, args.scene, args.at, args.shape):
        print(f"Saved {sheet}")


def choices(args) -> dict:
    return {key: getattr(args, key) for key in ("theme", "shape", "resolution", "fps", "quality", "format", "captions", "music")}


def add_choices(parser) -> None:
    """The options that a preset can have too. Without a default, so a preset's choice can be told apart."""
    parser.add_argument("--theme", choices=themes.names(), help="default: the storyboard's theme")
    parser.add_argument("--shape", choices=SHAPES, help="default: the storyboard's shape")
    parser.add_argument("--resolution", choices=("540p", "720p", "1080p", "4k"), help="default: 1080p, 720p for a draft, or 540p for a GIF")
    parser.add_argument("--fps", type=int, choices=(15, 30, 60), help="default: 30, or 15 for a GIF or a draft")
    parser.add_argument("--quality", choices=("draft", "standard", "high"),
                        help="default: standard. draft is a quick check, at 720p and 15 fps unless you choose others")
    parser.add_argument("--format", choices=("mp4", "hevc", "webm", "gif", "mov"),
                        help="default: mp4, which plays everywhere. hevc is smaller, webm is for web pages, gif is "
                             "silent, and mov has a clear background, for video editors")
    parser.add_argument("--captions", choices=("both", "burned", "srt", "off"),
                        help="default: both. In the picture, in a separate .srt file, both or off")
    parser.add_argument("--music", choices=("on", "quieter", "off"), help="default: on, as loud as the storyboard says")


def render(args) -> None:
    from yolin import save

    jobs = save.plan(args.preset, {**choices(args), "scene": args.scene, "start": args.start, "end": args.end}, args.extras)
    terminal = sys.stdout.isatty()

    def report(what, job, done, total):
        if terminal:
            print(f"\r{what} {f'{done * 100 // total}%' if total else '...'}".ljust(30), end="", flush=True)

    for result in save.run(args.project, jobs, args.check, report):
        if terminal:
            print("\r".ljust(31) + "\r", end="")
        if result.extras:
            print("Saved to go with it:")
            show(result.files)
            show_notes(result.notes)
        else:
            print(f"Saved {f'{result.name} ' if result.name else ''}in {result.seconds:.0f} seconds:")
            show(result.files)
            for note in result.notes:
                print(note)
        sys.stdout.flush()


def show(files) -> None:
    for file in files:
        size = file.stat().st_size / 1e6
        print(f"  {file}" + (f" ({size:.1f} MB)" if size >= 0.1 else ""))


def show_notes(notes) -> None:
    if notes:
        print("Before you post it:")
        for note in notes:
            print(f"  {note}")


def list_presets(args) -> None:
    from yolin import presets

    if args.save:
        presets.save(args.save, presets.Preset(**choices(args), about=args.about, extras=args.extras))
    elif args.remove:
        presets.remove(args.remove)
    elif args.about or args.extras or any(choices(args).values()):
        raise YolinError("Add --save and a name to keep these choices as a preset")
    print("\n".join(presets.describe()))


def list_themes(args) -> None:
    if args.new:
        print(f"Change the colors and fonts in {themes.start(args.new, args.like)}")
    elif args.check:
        print("\n".join(themes.check(args.check) or [f"Everything in '{args.check}' is easy to read"]))
    else:
        if args.remove:
            themes.remove(args.remove)
        print("\n".join(themes.describe()))


def list_voices(args) -> None:
    from yolin import own_voice

    if args.setup:
        own_voice.setup()
        print("Ready to copy voices")
    if args.new:
        if not args.recording:
            raise YolinError("Add --recording and a file with the voice to copy")
        notes = own_voice.add(args.new, args.recording, args.words, args.permission)
        print(f"Added '{args.new}'. The recording says: {own_voice.load(args.new)['words']}")
        print("\n".join(notes))
    elif args.remove:
        own_voice.remove(args.remove)
    if args.say:
        name = args.new or args.voice
        if not name:
            raise YolinError("Say which of your voices should read it: yolin voices VOICE --say TEXT")
        print(f"Saved {own_voice.sample(name, args.say)}")
    elif not args.new:
        print("\n".join(own_voice.describe()))


def narrate(args) -> None:
    from yolin import choose, narration, own_voice

    if args.setup:
        own_voice.setup(roles=("listener",))
        print("Ready to match recordings")
    if not args.project:
        if args.setup:
            return
        raise YolinError("Say which video it's for")
    project = Path(args.project)
    if args.file:
        source = Path(args.file).expanduser()
        if not source.is_file():
            raise YolinError(f"Can't find '{args.file}'")
        print("\n".join(narration.describe(narration.receive(project, source, args.scene))))
        choose.write(project, "recorded", True)
    elif args.remove:
        narration.remove(project, args.remove)
    if args.use:
        choose.write(project, "recorded", args.use == "on")
    listed = narration.listed(project)
    about = {"recorded": "recorded", "part": "partly recorded", "changed": "recorded, but its words have changed", "none": "not recorded"}
    print(f"The recorded narration is {'on' if listed['on'] else 'off'}. The rest is read by {listed['voice']}")
    print("\n".join(f"  {scene['id']}: {about[scene['state']]}" for scene in listed["scenes"]))


def list_brands(args) -> None:
    from yolin import brand

    names = ("name", "logo", "ring", "message", "links", "theme", "voice", "music", "corner")
    changes = {key: getattr(args, key) for key in names if getattr(args, key) is not None}
    if args.remove:
        brand.remove(args.remove)
    which = brand.save(args.brand, changes) if changes else args.brand
    if args.usual:
        if not which:
            raise YolinError("Say which brand should be the usual one: yolin brands BRAND --usual")
        brand.make_usual(which)
    elif which:
        brand.known(which)
    print("\n".join(brand.describe()))


def new(args) -> None:
    from yolin import templates

    chosen = templates.begin(args.project, args.template, args.theme, args.shape, args.brand)
    print(f"Started a video in {args.project.resolve()}")
    print("  script.md: the outline, with blanks in [brackets] to fill in")
    print("  storyboard.json: " + ", ".join(f"{key} {value['track'] if key == 'music' else value}" for key, value in chosen.items() if key != "title"))
    print("  inputs: a place for screenshots, clips and recordings")


def list_templates(args) -> None:
    from yolin import templates

    if args.new:
        print(f"Change the outline in {templates.copy(args.new, args.like)}")
    elif args.template:
        templates.load(args.template)
        print(templates.text(args.template))
    else:
        if args.remove:
            templates.remove(args.remove)
        print("\n".join(templates.describe()))


def review(args) -> None:
    from yolin import review

    print("\n".join(review.run(args.project)))


def publish(args) -> None:
    from yolin import publish

    files, notes = publish.run(args.project, args.theme, args.shape)
    print("Saved:")
    show(files)
    show_notes(notes)


def main() -> None:
    parser = argparse.ArgumentParser(prog="yolin", description="Make narrated, animated videos.")
    commands = parser.add_subparsers(required=True, metavar="command")

    def command(name, run, help, project=True):
        sub = commands.add_parser(name, help=help, description=help)
        if project:
            sub.add_argument("project", type=Path, help="the folder that holds the video's files")
        sub.set_defaults(run=run)
        return sub

    begin = command("new", new, "Start a video from a template, with your usual choices")
    begin.add_argument("--template", required=True, help="see yolin templates")
    begin.add_argument("--theme", choices=themes.names(), help="default: your brand's usual theme")
    begin.add_argument("--shape", choices=SHAPES, help="default: what suits the template")
    begin.add_argument("--brand", help="default: the usual one")
    see = command("inspect", inspect, "Look through the inputs, with pictures of what happens in each clip")
    see.add_argument("--file", help="look closely at one clip, such as inputs/demo.mov")
    see.add_argument("--at", type=float, nargs="+", metavar="SECONDS", help="the moments to look at")
    command("script", read_script, "Estimate the script's length, and compare it with the storyboard")
    command("check", check, "Check the storyboard for mistakes")
    live = command("preview", preview, "Open a live preview that updates as you edit")
    live.add_argument("--open", action="store_true", help="open it in your usual browser")
    live.add_argument("--port", type=int, help="default: the first free one from 8765")
    look = command("frames", frames, "Save pictures of the scenes, to check them")
    look.add_argument("--scene", help="look closely at one scene, after each cue and at its end")
    look.add_argument("--at", type=float, nargs="+", metavar="SECONDS", help="choose the moments")
    look.add_argument("--theme", choices=themes.names(), help="default: the ones that come with Yolin, and the video's own")
    look.add_argument("--shape", choices=SHAPES, help="default: the storyboard's shape")
    save = command("render", render, "Save as a video")
    add_choices(save)
    save.add_argument("--preset", nargs="+", metavar="NAME", help="use the choices in a preset, or save once for each of several")
    save.add_argument("--scene", help="save only this scene")
    save.add_argument("--from", dest="start", type=float, metavar="SECONDS", help="save only a part, from here")
    save.add_argument("--to", dest="end", type=float, metavar="SECONDS", help="and up to here")
    save.add_argument("--extras", action="store_true", help="make what yolin publish does too")
    save.add_argument("--no-check", dest="check", action="store_false", help="don't check the video afterwards")
    kept = command("presets", list_presets, "List the presets, or keep choices for saving as a new one", project=False)
    kept.add_argument("--save", metavar="NAME", help="keep these choices under a name, for all your videos")
    kept.add_argument("--remove", metavar="NAME", help="remove one of yours")
    kept.add_argument("--about", help="what it's for")
    kept.add_argument("--extras", action="store_true", help="make what yolin publish does too")
    add_choices(kept)
    looks = command("themes", list_themes, "List the themes, or make and check your own", project=False)
    looks.add_argument("--new", metavar="NAME", help="make a theme to change, for all your videos")
    looks.add_argument("--like", metavar="THEME", default="daylight", help="the theme it starts as a copy of. Default: daylight")
    looks.add_argument("--check", metavar="NAME", help="look for text and colors that are hard to see")
    looks.add_argument("--remove", metavar="NAME", help="remove one of yours")
    outlines = command("templates", list_templates, "List the outlines a video can start from, or make your own", project=False)
    outlines.add_argument("template", nargs="?", help="show the whole outline of this one")
    outlines.add_argument("--new", metavar="NAME", help="make a template to change, for all your videos")
    outlines.add_argument("--like", metavar="TEMPLATE", default="project-story", help="the one it starts as a copy of. Default: project-story")
    outlines.add_argument("--remove", metavar="NAME", help="remove one of yours")
    voices = command("voices", list_voices, "List your voices, or copy one from a recording, all on this computer", project=False)
    voices.add_argument("voice", nargs="?", help="one of yours, for --say")
    voices.add_argument("--setup", action="store_true", help="download what copies voices, about 6 GB")
    voices.add_argument("--new", metavar="NAME", help="what to call the voice")
    voices.add_argument("--recording", metavar="FILE", help="6 to 40 seconds of one person talking. 15 to 30 is best")
    voices.add_argument("--words", metavar="TEXT", help="what the recording says. Default: worked out by listening")
    voices.add_argument("--permission", action="store_true", help="it's your voice, or the person said yes to copying it")
    voices.add_argument("--say", metavar="TEXT", help="save a sentence, to hear what the voice is like")
    voices.add_argument("--remove", metavar="NAME", help="remove one of yours, with its recording")
    own = command("narration", narrate, "Use narration that you record, matched to the script on this computer", project=False)
    own.add_argument("project", nargs="?", help="the video's folder")
    own.add_argument("--setup", action="store_true", help="download what matches recordings, about 1 GB")
    own.add_argument("--file", help="a recording of the whole script, or of one scene with --scene")
    own.add_argument("--scene", metavar="ID", help="the scene that the recording is of")
    own.add_argument("--use", choices=("on", "off"), help="go back to the voice, or to the recordings")
    own.add_argument("--remove", metavar="ID", help="delete the recording of a scene")
    mine = command("brands", list_brands, "List your brands (a name, logo and links for closing screens), or make and change them", project=False)
    mine.add_argument("brand", nargs="?", help="what you call it, such as knitting. Default: the usual one")
    mine.add_argument("--name", help="the name to show: yours, or your site's or company's")
    mine.add_argument("--logo", metavar="FILE", help="a PNG with a clear background works best")
    mine.add_argument("--ring", action=argparse.BooleanOptionalAction, help="a thin ring in the theme's color, for a round logo")
    mine.add_argument("--message", help='a few words, such as "Thanks for watching"')
    mine.add_argument("--links", nargs="*", metavar="ADDRESS", help="up to three, shown as you write them")
    mine.add_argument("--theme", metavar="THEME", help="your usual theme for new videos")
    mine.add_argument("--voice", metavar="VOICE", help="your usual voice")
    mine.add_argument("--music", metavar="MOOD", help="your usual music")
    mine.add_argument("--usual", action="store_true", help="use this one for videos that don't say which")
    mine.add_argument("--remove", metavar="BRAND", help="remove one of yours")
    mine.add_argument("--corner", metavar="PLACE", help="top-left or top-right, to usually keep the logo there")
    command("review", review, "Check the last saved video for cut-off text, private details and timing")
    post = command("publish", publish, "Make the thumbnail, description and transcript to post with the video")
    post.add_argument("--theme", choices=themes.names(), help="for the thumbnail. Default: the storyboard's theme")
    post.add_argument("--shape", choices=SHAPES, help="for the thumbnail. Default: the storyboard's shape")
    for name, help in (("setup", "Install what Yolin needs, and check that it works"), ("doctor", "Say what's installed and what's missing")):
        commands.add_parser(name, help=help)  # bin/yolin does these, since they have to work before the rest
    args = parser.parse_args()
    try:
        args.run(args)
    except YolinError as error:
        sys.exit(str(error))
