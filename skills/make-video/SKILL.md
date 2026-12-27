---
name: make-video
description: Make a narrated, animated video with Yolin from a prompt, screenshots, GIFs, screen recordings or notes. Use when the user asks for an explainer, demo or walkthrough video, or wants to change one made with Yolin.
---

# Make a video with Yolin

Run Yolin as `"${CLAUDE_PLUGIN_ROOT}/bin/yolin"`. If it says it isn't set up, follow the
setup steps in `${CLAUDE_PLUGIN_ROOT}/README.md`, after telling the user what they install.

## Steps

1. **Gather.** Put the project in the user's own folder, never inside the plugin:
   `<name>/inputs/` for screenshots, GIFs and recordings, `<name>/storyboard.json`, and
   optionally `<name>/style.css`. Look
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

Charts and lists. All of them take an optional `heading`:

| Component | Shows | Props | Cues |
|---|---|---|---|
| `number-line` | Where values sit on a scale | `max`, `min`, `markers` (`at`, `label`, `color`), `range` (`from`, `to`, `label`) | `draw`, `item-1`... |
| `timeline` | Events in order, 2 to 6 | `events` (`when`, `label`) | `item-1`... |
| `bars` | Amounts side by side, 2 to 8 | `items` (`label`, `value`, `highlight`), `max` | `draw`, `item-1`... |
| `progress` | How far along things are, up to 4 | `items` (`label`, `value`, `note`), `max` (100) | `fill`, `item-1`... |
| `stacked-bars` | Totals split into 2 to 4 parts | `parts` (names), `rows` (`label`, `values`) | `draw`, `item-1`... |
| `compare` | One number before and after | `before` and `after` (`label`, `value`), `note` | `before`, `after`, `note` |
| `line-chart` | Change over time, up to 4 lines | `labels`, `series` (`name`, `values`), `min` (0), `note` | `draw`, `note` |
| `status` | Where things stand, up to 6 | `items` (`text`, `status`, `note`) | `item-1`... |
| `checklist` | Things ticked off, up to 7 | `items` (`text`, `ok`) | `item-1`... |

- `item-2` is the second entry in the list. Entries without a cue follow the one before.
- `status` is `done`, `doing`, `todo` or `blocked`. `"ok": false` shows a cross.
- `color` is 1 to 4, from the theme's chart colors.
- Charts with numbers also take `prefix`, `suffix` and `decimals`.
- `${CLAUDE_PLUGIN_ROOT}/examples/charts/storyboard.json` uses every one of them.

Choose the chart by what the viewer should notice, and say that in the narration. A single
number is a `stat`, not a chart. Only show numbers the user gave you or that you worked out
from their data. Never invent any to fill a chart, and if some are examples, say so on screen.

### Code

`code` shows a code panel and walks through it. Give `code` (the text) or `file` (a text file
in `inputs`), and optionally:

| Prop | Meaning |
|---|---|
| `heading`, `title` | Text above the panel, and the file name on it |
| `lines` | The part to show, such as `"10-40"`. The rest is left out |
| `language` | Such as `python` or `bash`. Worked out from the file name if there is one |
| `steps` | `lines` to highlight, each with an optional short `note`. Cues: `item-1`... |
| `typing` | `true` types the code out, starting at the cue `type` |

- Step lines are counted as in the file. The panel scrolls to each step by itself.
- Lines can have up to 100 characters, but under 70 is much easier to read. Show the few lines
  that matter, not whole files.
- Copy the code exactly. If you shorten it, tell the user.
- Look for passwords, keys, tokens and private addresses first, and don't show them.

### Diagrams

`diagram` draws boxes and arrows step by step, and works out where they go.

| Prop | Meaning |
|---|---|
| `heading` | Text above the diagram |
| `boxes` | 2 to 12, each with `id`, `label`, and optional `note` and `color` (1 to 4). Cues: `item-1`... |
| `arrows` | `from` and `to` (box ids), and optional `label` and `both` (a tip at each end). Cues: `arrow-1`... |
| `direction` | `right` or `down`. Leave it out to use whichever fits best |

- List boxes in the order they're mentioned. An arrow appears once both of its boxes have, so
  it only needs a cue if it comes later.
- Four to seven boxes work best. Split anything bigger into two scenes.
- Use color for the one or two boxes that matter, not all of them.
- `[data-box="pump"]` in `style.css` styles one box.

`${CLAUDE_PLUGIN_ROOT}/examples/code-and-diagrams/storyboard.json` uses both.

### Screenshots and clips

`media` is a path such as `inputs/dashboard.png`. PNG, JPG, WebP, GIF, MOV, MP4 and WebM
work. Clips play from the start of their scene without sound, and hold their last frame.

## Custom looks

The themes and components are starting points, not limits. When the user wants something to
look different ("make the line wider", "a bigger green number"), write CSS in the project's
`style.css`. It applies on top of the theme, to this video only. Don't tell the user that
something can't be changed because it has no field in the storyboard.

- Class names are in `${CLAUDE_PLUGIN_ROOT}/runtime/stage.css`: `.rule`, `.number`, `.label`,
  `.chip`, `.frame`, `.captions span` and so on. Colors and fonts are variables, listed in
  `runtime/themes/`.
- `[data-scene="readings"] .number` styles one scene, by its `id`. `[data-theme="daylight"]`
  styles one theme.
- The line under a title takes its length from `--rule-width`. `var(--text-width)` makes it
  as wide as the title.
- Animations set `transform` and `opacity`, so use `translate`, `scale`, margins or colors
  to adjust things that move.
- CSS animations and transitions are refused, because they wouldn't match between the
  preview and the saved video. Loading anything from the web is refused too.
- Everything is laid out on a 1920 x 1080 page. Keep the bottom 200 pixels clear for
  captions.

After each change, look at every scene it affects, in each theme the user plans to save.
Check for overflowing text, overlaps and colors that are hard to read.

## Saving

| Option | Choices | Default |
|---|---|---|
| `--theme` | `midnight`, `daylight` | The storyboard's theme |
| `--resolution` | `720p`, `1080p`, `4k` | `1080p` |
| `--fps` | `30`, `60` | `30` |
| `--quality` | `draft` (720p, 15 fps), `standard`, `high` | `standard` |
| `--captions` | `both`, `burned`, `srt`, `off` | `both` |
