# Yolin

A Claude Code plugin that turns prompts, screenshots, recordings and notes into narrated,
animated videos, with voiceover, music and captions. Rendering runs on your own computer
with free, open-source software.

**Status:** early development. The core engine works, with titles, big numbers,
screenshots, clips, nine kinds of chart or list, code panels, diagrams, summaries and
scenes written for one video, in seven themes or your own. Private details in screenshots and clips can
be blurred. Videos can be wide, vertical or square, with eight transitions between
scenes, camera moves, and effects such as typewriter text, highlighter strokes and rings
timed to the narration, with their own sound effects. The music is composed for each video,
in seven moods, or comes from a file of yours. Progress is tracked in the issues.

## Try the sample

After the setup below:

```bash
bin/yolin preview examples/plant-bot
bin/yolin render examples/plant-bot
```

`preview` opens a live version at http://127.0.0.1:8765 that updates as you edit
`storyboard.json`, or `style.css`, which holds the looks for that one video. Its **Save as
video** button has all the choices for saving. `render` does the same from the terminal. It saves
an MP4 and subtitles in `examples/plant-bot/out/`. Add `--help` to see the options.

`examples/everything` has every kind of scene in one video. `examples/charts`,
`examples/code-and-diagrams` and `examples/custom-scenes` show more of some of them,
`examples/transitions` shows every way to go from one to the next, `examples/effects`
has every effect, and `examples/camera` has the camera moves and confetti.
`examples/sounds` has the sound effects, and `examples/quick-tip` is a vertical video made from a template.
`bin/yolin frames` saves pictures of every scene, to check them quickly, and
`bin/yolin inspect` shows what's in a project's screenshots and recordings. `bin/yolin script`
estimates how long a script will take, and compares it with the video's narration.
After saving a video, Yolin checks it for cut-off text, private details and timing problems. The
text in pictures is read by macOS on your computer, and isn't sent anywhere.
`bin/yolin publish` makes what goes with a video when you post it: a thumbnail, a description
with chapters, and a transcript.
`bin/yolin render` can also save one scene, or a GIF, a web video or a clip without a background:

```bash
bin/yolin render examples/plant-bot --scene readings --format gif
```

Presets are named sets of choices, and several can be saved at once. `bin/yolin presets` lists
them, and keeps your own:

```bash
bin/yolin render examples/plant-bot --preset youtube blog shorts
```

A closing screen can show your name, logo and links. Set them up once, for all your videos. You
can have several brands. The **Brand** menu in the preview creates one, changes it, or shows it in a
video. They're kept in `~/.config/yolin/brands/`
on your computer, and aren't part of the plugin:

```bash
bin/yolin brands --name "Ada Fern" --logo fern.png --links ada.example
```

Templates are outlines for common kinds of videos, such as a project story, a feature demo or a quick
tip. `new` starts a video from one, with your brand's usual choices, and `bin/yolin templates` lists them:

```bash
bin/yolin new ~/Movies/my-tip --template quick-tip
```

Videos can also be read in your own voice, copied from a short recording. It needs a Mac with Apple
Silicon and an extra download of about 6 GB. The recording stays on your computer, in
`~/.config/yolin/voices/`. Only copy your own voice, or that of someone who said yes to it:

```bash
bin/yolin voices --setup
bin/yolin voices --new my-voice --recording me.m4a --permission --say "Hello, this is a test."
```

The preview can do this as well, with its **Voice** menu and **Add a voice** button.

You can also narrate a video yourself. **Read the script yourself** in the preview shows it scene by scene, and
the captions and animations follow your recording. The recordings stay in the video's folder. This also
needs a Mac with Apple Silicon, and a download of about 1 GB. A recording made elsewhere works too:

```bash
bin/yolin narration --setup
bin/yolin narration path/to/video --file me.m4a
```

Custom scenes are scripts that run in your browser. They can't load anything from the web, but
look through the `scenes` folder of a project from someone else before you preview it.

## Development setup

Tested on a Mac with Apple Silicon and Python 3.13.

```bash
brew install ffmpeg
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
.venv/bin/python scripts/check_setup.py
```

The last command makes a 3-second test video at `out/check.mp4`. The first run also
downloads the voice files (about 350 MB) to `~/.cache/yolin`.

Run the tests with `.venv/bin/python -m unittest`.

## Name

The name is inspired by the Nahuatl words *yoli* (to live) and *ollin* (movement).
