---
name: setup
description: Set up Yolin, or find out why it doesn't work. Use when the user asks to install, set up, update or fix Yolin, or when a yolin command says that it isn't set up.
---

# Set up Yolin

Run Yolin as `"${CLAUDE_PLUGIN_ROOT}/bin/yolin"`.

1. Run `yolin doctor`. It lists what's there, what's missing, and how to get it. If everything is
   there, say so and go to the last step.
2. Tell the user what will be installed, and ask before going on:
   - With Homebrew, only what's missing: Python 3.13 (`brew install python@3.13`) and FFmpeg
     (`brew install ffmpeg`). If they don't have Homebrew, point them to https://brew.sh. They have
     to install it themselves, since it asks for their password.
   - With `yolin setup`: Yolin's libraries, a browser that draws the videos, and the voices. About
     1.5 GB, in `~/.cache/yolin` and Playwright's own folder.
3. Install what they agreed to. `yolin setup` can take several minutes, so run it in the background.
   It's safe to run again if it stops halfway. It ends by making a 3-second test video, and says where.
4. Offer a first video. Ask what they'd like to explain or show, and use the make-video skill. Or
   show them the sample: copy `${CLAUDE_PLUGIN_ROOT}/examples/plant-bot` to a folder of theirs, such
   as `~/Movies/plant-bot`, and open a preview of the copy, as the make-video skill says.

Don't offer to copy the user's voice (6 GB more) or to match their recordings (1 GB more) during
setup. Both can be added later, from the preview or with the make-video skill.

Yolin has only been tested on Macs with Apple Silicon. On another computer, say so before
installing anything. Windows isn't supported.

To remove everything, uninstall the plugin and delete `~/.cache/yolin`. Before deleting
`~/.config/yolin`, ask, since it has the user's own brands, themes, presets and voice recordings.
