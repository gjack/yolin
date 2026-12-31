# Yolin

A Claude Code plugin that turns prompts, screenshots, recordings and notes into narrated,
animated videos, with voiceover, music and captions. Rendering runs on your own computer
with free, open-source software.

A video can have titles, charts, code, diagrams, screenshots, clips, or scenes written just for it,
in seven themes or your own, and in wide, vertical or square. Voices, music and sound effects are
included, and private details in screenshots can be blurred. It's at an early stage. What's planned is in the issues.

## Install

You need [Claude Code](https://code.claude.com) and a Mac with Apple Silicon. Other computers haven't been
tested, and Windows isn't supported. In Claude Code:

```
/plugin install yolin --marketplace gjack/yolin
```

Then ask Claude to **set up Yolin**. It checks what's missing and asks before installing it. If you'd
rather do it yourself, get Python and FFmpeg from [Homebrew](https://brew.sh), and run the rest from a
copy of this repo:

```bash
brew install python@3.13 ffmpeg
bin/yolin setup
```

That downloads about 1.5 GB, and ends by making a 3-second test video. `bin/yolin doctor` says what's
there and what's missing.

## Make a video

Tell Claude what you want, in your own words, and where your screenshots, recordings or notes are:

> Make a 60-second video about this project, from the README and the screenshots in this folder.

Claude writes a script for you to approve, then opens a preview that updates as you ask for changes.
From there, you can choose the voice, music and theme. Nothing is saved until you say so. Everything is made on your
computer. Claude sees what you give it to make the video, as with anything else you share with it.

## From the command line

Claude uses these commands, and you can too, from a copy of this repo. To try the sample:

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

## Work on Yolin itself

Tested on a Mac with Apple Silicon and Python 3.13. With a `.venv` folder in the repo, `bin/yolin` uses that:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
bin/yolin setup
.venv/bin/python -m unittest
```

## Update it

```bash
claude plugin marketplace update gjack
claude plugin update yolin@gjack
```

Then start a new session.

## Remove it

Uninstall the plugin, and delete `~/.cache/yolin`. Your own brands, themes, presets and voice recordings
are in `~/.config/yolin`. Your videos stay where you saved them.

## License

[MIT](LICENSE). What Yolin downloads during setup has its own licenses, listed in [THIRD_PARTY.md](THIRD_PARTY.md).

## Name

The name is inspired by the Nahuatl words *yoli* (to live) and *ollin* (movement).
