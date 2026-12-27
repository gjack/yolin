---
name: make-video
description: Make a narrated, animated video with Yolin from a prompt, screenshots, GIFs, screen recordings or notes. Use when the user asks for an explainer, demo or walkthrough video, or wants to change one made with Yolin.
---

# Make a video with Yolin

Run Yolin as `"${CLAUDE_PLUGIN_ROOT}/bin/yolin"`. If it says it isn't set up, follow the
setup steps in `${CLAUDE_PLUGIN_ROOT}/README.md`, after telling the user what they install.

## Steps

1. **Gather.** Put the project in the user's own folder, never inside the plugin:
   `<name>/inputs/` for screenshots, GIFs and recordings, and `<name>/storyboard.json`. Look
   at every image. For clips, sample a few frames with FFmpeg. Tell the user if you see
   names, emails, keys or other personal data, and ask before using that file.
2. **Agree on the script.** Show the user the scenes and the full narration. Wait for their
   approval before building.
3. **Build.** Write `storyboard.json`, then run `yolin check <project>`.
4. **Preview.** Run `yolin preview <project>` in the background and open the address it
   prints in the browser pane. The page updates by itself when the storyboard changes.
   Only changed sentences are voiced again.
5. **Revise** until the user is happy. They may refer to times ("at 0:42") or scene names.
   `cache/timeline.json` has the exact time of every scene, sentence and cue.
6. **Save.** Run `yolin render <project>`, then look at a few frames of the result before
   saying it's done. Give the user the path to the file in `out/`.

## Writing narration

- Write for the ear: short sentences, plain words, one idea each. About 150 words fill a
  minute.
- Each sentence becomes one caption, so keep it under about 90 characters.
- Say what matters, and let the screen show the detail.
- Spell numbers the way they should be read. If a name is read wrongly, add it to
  `pronunciations`, or set `say` on that sentence.

## Storyboard

`${CLAUDE_PLUGIN_ROOT}/examples/plant-bot/storyboard.json` is a complete example.

| Field | Meaning |
|---|---|
| `title` | Name of the video |
| `theme` | `midnight` (default) or `daylight` |
| `voice` | A Kokoro voice, `af_heart` by default. `am_michael` is a male option |
| `speed` | 0.5 to 2, normally 1 |
| `pronunciations` | Word to spelling, for example `{"GIF": "jif"}` |
| `music` | `{"track": "calm", "volume": 0.12}`, or `null` for none |
| `scenes` | A list of scenes with `id`, `component`, `props`, `sentences` and optional `chapter` |

A sentence has `text`, and optionally `cue` (the animation it starts), `cue_at` (0 to 1, how
far into the sentence), `pause` (seconds of silence afterwards) and `say`.

| Component | Props | Cues |
|---|---|---|
| `title` | `heading`, `subheading`, `media` | `subheading`, `media` |
| `stat` | `to`, `label`, `from`, `prefix`, `suffix`, `decimals`, `note` | `count-up`, `note` |
| `media` | `media`, `heading`, `zoom` (`x` and `y` from 0 to 1, and `scale`) | `zoom`, `zoom-out` |

`media` is a path such as `inputs/dashboard.png`. PNG, JPG, WebP, GIF, MOV, MP4 and WebM
work. Clips play from the start of their scene without sound, and hold their last frame.

## Saving

| Option | Choices | Default |
|---|---|---|
| `--theme` | `midnight`, `daylight` | The storyboard's theme |
| `--resolution` | `720p`, `1080p`, `4k` | `1080p` |
| `--fps` | `30`, `60` | `30` |
| `--quality` | `draft` (720p, 15 fps), `standard`, `high` | `standard` |
| `--captions` | `both`, `burned`, `srt`, `off` | `both` |
