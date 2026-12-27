# Yolin

A Claude Code plugin that turns prompts, screenshots, recordings and notes into narrated,
animated videos, with voiceover, music and captions. Rendering runs on your own computer
with free, open-source software.

**Status:** early development. There is nothing to use yet. Progress is tracked in the
issues.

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

## Name

The name is inspired by the Nahuatl words *yoli* (to live) and *ollin* (movement).
