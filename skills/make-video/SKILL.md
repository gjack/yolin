---
name: make-video
description: Make a narrated, animated video with Yolin from a prompt, screenshots, GIFs, screen recordings or notes, with a live preview before saving. Use when the user asks for an explainer, demo or walkthrough video, or wants to change one made with Yolin.
---

# Make a video with Yolin

Run Yolin as `"${CLAUDE_PLUGIN_ROOT}/bin/yolin"`. If it says it isn't set up,
or that it needs other libraries, use the setup skill first.

## Steps

1. **Gather.** Run `yolin brands` to see the user's usual choices (see The user's brands). If a
   template fits, start with `yolin new` (see Templates). Put the project in the user's own folder, never inside the plugin:
   `<name>/inputs/` for screenshots, GIFs and recordings, `<name>/storyboard.json`, and
   optionally `<name>/style.css` and `<name>/scenes/`. Run `yolin inspect <project>`, then
   look at every image and at the pictures it saves of each clip. Read the notes, and the
   project's README or code if the video is about one. Tell the user if you see names,
   emails, keys or other personal data, and offer to blur them (see Hiding private details).
2. **Agree on the script.** Write `<name>/script.md` (see The script), run
   `yolin script <project>`, and show the user the file. They can change it themselves or say
   what to change. Wait for their approval before building.
3. **Build.** Read `script.md` again, since the user may have changed it. Write
   `storyboard.json`, then run `yolin check <project>`. It also reports narration that isn't
   what the script says.
4. **Check it yourself.** Run `yolin frames <project>`, look at the pictures it saves, one per
   scene in each theme, and fix what's wrong.
5. **Open the preview, and stop there.** Always do this without being asked, before saving anything.
   Run `yolin preview <project>` in the background and leave it running. If you have a browser pane,
   open the address it prints there and bring it into view. Otherwise, add `--open`, which shows it
   in the user's own browser. Tell them that it's ready, that they can play it, ask you for changes or
   use the menus under the video, and that you'll save it when they say so. Then end your turn and wait.
   Asking for a video isn't asking to save it: only skip the wait if they said that they don't want
   to see it first. The page updates by itself when the storyboard changes, and only changed
   sentences are voiced again.
6. **Revise** until the user is happy. They may refer to times ("at 0:42") or scene names.
   `cache/timeline.json` has the exact time of every scene, sentence and cue. When the
   narration changes, change `script.md` too. Never change approved words without saying so.
7. **Save, once they say it's good.** Run `yolin render <project>`. It also checks the result (see The final check).
   Look at the picture it saves of each finding, fix what's wrong and save again. Then look at
   a few frames yourself before saying it's done. Give the user the path to the file in `out/`,
   and tell them about anything the check found that you left.

8. **Get it ready to post**, if the user plans to. See Posting it.

The user can also save by themselves, with **Save as video** in the preview. It has the same
choices, checks the result and shows what it found. Tell them it's there. Their files are in
`out/` too, so look at those when they ask about something the check found.

## The script

`script.md` is for the user to read, so describe what they'd see in plain words, without
component names or settings. `${CLAUDE_PLUGIN_ROOT}/examples/plant-bot/script.md` is an example.

```markdown
# The video's title

Who it's for, and the look, sound and shape.

## A name for the scene

What's on screen, which files from `inputs` it uses, and what moves.

> One sentence of narration on each line.
> And the next one.
```

`yolin script <project>` writes the estimated length under the title, and lists how long each
scene takes and sentences too long for one caption. The estimate is for `af_heart` at normal
speed. The real length comes from the preview.

## Templates

A template is an outline for a kind of video: its scenes, what each one says and how long it takes.

| Template | For |
|---|---|
| `project-story` | Something the user built |
| `feature-demo` | One thing in action, with a recording or screenshots |
| `how-it-works` | An idea or a system, one piece at a time |
| `quick-tip` | One short lesson. Vertical |
| `bug-story` | Something that broke, and the fix |

1. Pick the one that fits and tell the user which, or use the one they name. When none does, write
   the script without one. A video never has to follow a template.
2. `yolin new <project> --template quick-tip` makes the folder, `script.md` with the outline, and
   `storyboard.json` with the brand's usual choices and no scenes. `--theme`, `--shape` and
   `--brand` choose something else. It never replaces a video that's there.
3. Run `yolin templates quick-tip` to read the notes in `<!-- -->`: which components suit each
   scene, and about how long it should be.
4. Replace every blank in `[brackets]` with what the user gave you. Ask for what's missing, or drop
   the scene. Never fill one in with something made up, such as a number or a reason. Rename, add,
   merge and reorder scenes when that tells it better. `yolin script` lists the blanks left in the
   title and narration. Look for the others yourself.
5. Go on with the steps above, from the user reading the script. Add the scenes to the
   storyboard once they approve it, and update its `title`.

`examples/quick-tip` was made this way. Users can have templates of their own, for all their videos:
`yolin templates --new book-review --like how-it-works` copies one to `~/.config/yolin/templates/`.
Change it there, and run `yolin templates` to check that it can be read. When the user likes how one
of their videos went and plans more like it, offer to make a template from its script.
`--remove` deletes one of theirs. Ask first.

## The final check

After saving, `yolin render` looks for cut-off, covered or tiny text, private details, captions
that go by too fast, things that barely show, long stretches where nothing happens, and sound
that's late or missing. `yolin review <project>` does it again without saving.

- It reads the text in the video and its pictures with macOS's own text recognition, on this
  computer. It knows what emails, keys, passwords, phone and card numbers look like, but not
  names. List the names and other words that must never show in the storyboard, such as
  `"private": ["Ada Fern"]`. Do this whenever you blur a name.
- Findings marked "may be fine" are for you to judge. A zoom often cuts some text at its edge.
- Finding nothing doesn't prove that nothing is there, mostly in small or blurry pictures and in
  clips. Still look for yourself, and ask the user to confirm that nothing private is left.
- Never repeat a password or key it finds, in the chat or in a file.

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
| `theme` | `midnight` (default) or another. See Themes |
| `shape` | `wide` (default), `vertical` or `square` |
| `voice` | A Kokoro voice, `af_heart` by default. `am_michael` is a male option. Or one of the user's own. See The user's own voice |
| `recorded` | `true` to use the narration the user recorded. `voice` reads what isn't recorded. See Narration the user records |
| `speed` | 0.5 to 2, normally 1. It doesn't change recorded narration |
| `pronunciations` | Word to spelling, for example `{"GIF": "jif"}` |
| `music` | `{"track": "calm", "volume": 0.12}`, or `null` for none. See Music |
| `sounds` | `{"pack": "subtle"}`, or `null` for none. See Sound effects |
| `brand` | Which of the user's brands, or leave it out for the usual one |
| `corner` | `top-left` or `top-right`, to keep the user's logo there. See The user's brands |
| `private` | Names and other words that must never show. See The final check |
| `description` | What goes under the video where it's posted. See Posting it |
| `thumbnail` | `component` and `props`, like a scene. See Posting it |
| `motion` | `calm`, `normal` (default) or `lively` |
| `scenes` | A list of scenes with `id`, `component`, `props`, `sentences` and optional `chapter`, `transition` and `effects` |

A sentence has `text`, and optionally `cue` (the animation it starts), `cue_at` (0 to 1, how
far into the sentence), `pause` (seconds of silence afterwards) and `say`.

| Component | Props | Cues |
|---|---|---|
| `title` | `heading`, `subheading`, `media` | `subheading`, `media` |
| `stat` | `to`, `label`, `from`, `prefix`, `suffix`, `decimals`, `note` | `count-up`, `note` |
| `stats` | `items` (2 or 3 of `to`, `label`, `from`, `prefix`, `suffix`, `decimals`), `heading`, `note` | `count-up`, `item-1`..., `note` |
| `summary` | `items` (1 to 5 of `text`, `note`), `heading`, `next` (a link or next step) | `item-1`..., `next` |
| `media` | `media`, `heading`, `zoom` (`x` and `y` from 0 to 1, and `scale`) | `zoom`, `zoom-out` |

| `closing` | Nothing, to use the user's brand, or `name`, `logo`, `message`, `links`. See The user's brands | `links` |

End most videos with a `summary` or a `title`. A summary repeats the main points in a few
words each, and adds nothing new. `${CLAUDE_PLUGIN_ROOT}/examples/everything` has every kind
of scene.

### Hiding private details

`blur` in the storyboard makes parts of a file in `inputs` unreadable, in every scene that
uses it, custom scenes included:

```json
"blur": {
  "inputs/team.png": [{ "x": 0.04, "y": 0.2, "width": 0.4, "height": 0.7 }],
  "inputs/demo.mov": [{ "x": 0.7, "y": 0, "width": 0.3, "height": 0.1, "from": 2, "to": 5.5 }]
}
```

- Boxes are fractions of the picture, measured from its top left corner. Make them a little
  larger than the text.
- In a clip, `from` and `to` are seconds into the clip. Without them, the box stays for all of
  it. A box doesn't follow things that move or scroll, so cover everywhere they go.
- The page gets a copy with the blur already in it, and the original stays unchanged.
- Check it closely: `yolin frames <project> --at` with several times, zoomed-in moments
  included. For clips, check the first and last moment each detail is visible. Then ask the
  user to confirm that nothing private is left. Passwords and keys are better cropped out.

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

`yolin inspect <project>` lists what's in `inputs`. For each clip it saves a sheet of up to 12
moments that differ from each other, with their times, and says when nothing changes for a
while. To read something small or find an exact moment, look closer with
`yolin inspect <project> --file inputs/demo.mov --at 12.5 13`.

To show only part of a clip, cut it into a new file in `inputs` with FFmpeg, and encode it
again so the cut is exact. Never change the user's original.

## Transitions

`transition` on a scene says how it comes in after the one before. On the storyboard itself, it
sets the usual one for the whole video.

| Transition | Looks like | Good for |
|---|---|---|
| `fade` | One scene fades into the next. The default | Most changes |
| `move` | What both scenes share glides to its new place | Going on with the same picture, diagram or code |
| `slide`, `slide-up` | The new scene pushes the old one out | Steps in order. `slide-up` suits vertical videos |
| `wipe` | A line in the accent color sweeps across | A new topic |
| `zoom` | Goes into the old scene and out into the new one | Getting to the details |
| `blur` | Out of focus, then back | A softer change, or time passing |
| `cut` | Instant | Quick lists, surprises |

`move` finds what's the same by itself: a heading or label with the same words, the same
picture, a diagram box with the same `id`, or the same line of code. To use it, repeat those in
the next scene and change the rest: a `title` with a picture and then a `media` scene with it, a
diagram and then the same one with more boxes, or code before and after an edit.

- Words must appear once in each scene, and wrap the same way in both. Clips don't move.
- In custom scenes, give an HTML element or a whole `svg` the same `el.dataset.move = "name"`
  in both.
- If nothing matches, the scene fades in, and `yolin frames` says so.

Keep `fade` or `move` for most of a video. Use one other kind for new topics, and always the
same one. A different transition every time looks busy.
`${CLAUDE_PLUGIN_ROOT}/examples/transitions/` shows them all. `yolin frames --scene` includes a
picture taken halfway through.

## Effects

`effects` on a scene is a list of extras, each on one part of it. Use them when the user asks,
or when a moment really calls for one. One or two per scene is plenty, and most scenes need none.

```json
"effects": [
  {"effect": "typewriter", "on": "heading"},
  {"effect": "highlight", "on": "every native version", "when": "broken"},
  {"effect": "ring", "on": "picture", "x": 0.735, "y": 0.21, "size": 0.17, "when": "moisture"}
]
```

- `on`: words exactly as they're shown on screen, or `heading`, `picture`, `number`, `note` or
  `code`.
- `when`: words from this scene's narration. The effect starts about when they're said.

| To draw attention (`when` is needed) | What it does |
|---|---|
| `highlight` | A highlighter stroke behind the words |
| `underline` | A line drawn under the words |
| `ring` | A ring around the words, or around a spot on a picture. `until` takes it away |
| `glow` | Two soft pulses of light |
| `shine` | A light sweeps across once |
| `shake` | A small shake, for something that went wrong |
| `focus` | Everything else goes out of focus. `until` brings it back |
| `confetti` | Thrown from both sides, for about four seconds. No `on`. At most once in a video |

| To appear (without `when`, at the usual moment) | What it does |
|---|---|
| `typewriter` | Letter by letter. For short text, such as a title or a command |
| `words` | One word at a time |
| `pop` | Grows into place with a small bounce |
| `slide-in` | In from the left |
| `reveal` | Uncovered from left to right |

| Camera moves on a picture or clip | What it does |
|---|---|
| `drift` | Slowly closer to `x` and `y` (the middle by default) |
| `pan` | Across it, from `x` and `y` to `to_x` and `to_y` |
| `tilt` | Seen a little from the side, turning slowly back. Can also be `on` something else |

- Camera moves go on for the whole scene, unless `when` and `until` say otherwise (`tilt` only
  takes `when`). `scale` is how close `drift` and `pan` get: 1.12 and 1.6 by default.
- A scene can have one of `drift`, `pan` or the `zoom` cue. Zoom in to show a detail, pan for
  a picture with several, and drift to keep a still picture from feeling stuck.
- Don't use camera moves on a picture that comes in or leaves with a `move` transition.
- `focus` on words keeps their whole row, bar, box or line of code. On a `picture`, `x`, `y`
  and `size` say which spot to keep.
- A ring on a picture needs `x` and `y`, the middle of the spot from 0 to 1 across and down the
  picture. `size` is how wide the ring is compared with the picture. It follows zooms.
- On words inside a box, a row or a note, `glow`, `shine`, `shake`, `pop`, `slide-in` and
  `reveal` take the whole box, row or note.
- `when` has to come after the thing it's on has appeared. Check with `yolin frames`, which
  includes a moment after each effect.

`${CLAUDE_PLUGIN_ROOT}/examples/effects/` shows the ways to draw attention and appear, and
`${CLAUDE_PLUGIN_ROOT}/examples/camera/` the camera moves, focus and confetti.

### Motion

`motion` on the storyboard is how lively the whole video feels. It changes how things arrive,
never where they end up.

- `calm`: they move less and take longer, without bouncing. For serious or detailed topics.
- `normal`: the default.
- `lively`: they come from further away, faster, and bounce into place. For fun or short videos.

## Sound effects

Without `sounds` on the storyboard, only the effects that stand out are heard: `confetti`,
`pop`, `shake` and `shine`. When the user asks for sound effects, add `sounds`:

```json
"sounds": {"pack": "playful"}
```

| Pack | Sounds like | Good for |
|---|---|---|
| `subtle` | Short and quiet. The default | Most videos |
| `playful` | Higher and bouncier | Fun or short videos |
| `cinematic` | Deeper, with longer whooshes | Launches, big reveals |

- Then these are heard too: transitions other than `fade` and `cut`, zooms, typing, numbers
  counting up, notes, the other effects, and items with their own cue. Items marked done get a
  chime, and blocked or crossed ones two falling notes.
- `"amount": "some"` goes back to only the effects that stand out, with the pack you choose.
- `volume` is 1 by default, up to 2. `"sounds": null` means none at all.
- `"sounds": false` on a scene keeps that scene quiet.
- What appears without its own cue is silent, and so is what a custom scene draws. If the user
  misses a sound, give that thing a cue.

`${CLAUDE_PLUGIN_ROOT}/examples/sounds/` has them all.

## Custom scenes

When no component tells the story well, or the user describes something of their own ("a plant
that wilts and recovers"), draw the scene from scratch. Prefer a component when one fits. Tell
the user in the script which scenes will be custom.

```json
{ "id": "thirst", "component": "custom",
  "props": { "file": "scenes/thirst.js", "data": { "dry": 18 }, "media": { "photo": "inputs/plant.jpg" } },
  "sentences": [ { "text": "The soil dries out.", "cue": "dry" } ] }
```

```js
import { addHeading, progress, svg } from "/runtime/parts.js";

export default function (scene, { data, media }) {
  addHeading(scene, "Thirsty");
  const dry = scene.cue("dry", scene.start + 1); // when the cue fires, or a time to use without one
  const picture = svg(scene.el, "svg", { viewBox: "0 0 1600 640", width: 1600, height: 640 });
  const level = svg(picture, "rect", { width: 80, height: 400, fill: "var(--chart-1)" });
  scene.onFrame((t) => level.setAttribute("height", 400 - 300 * progress(t, dry, 2, "inOut")));
}
```

| Tool | Does |
|---|---|
| `scene.room.width`, `scene.room.height` | The space above the captions, which depends on the shape |
| `scene.narrow` | `true` for vertical and square videos |
| `scene.el`, `scene.start`, `scene.end` | The scene's element, and its times in seconds |
| `scene.cue(name, fallback)` | When a cue fires. Any name works, as long as the script uses it |
| `scene.add(parent, tag, className, text)` | Adds an element |
| `scene.tween(el, start, length, { opacity, x, y, scale }, ease)` | Animates, each value as `[from, to]` |
| `scene.onFrame((t) => ...)` | Draws anything else at time `t` |
| `scene.media(parent, media.photo, width, height)` | A framed picture or clip from `media` |
| `roomBelow(scene, heading)` | In `/runtime/parts.js`: the height left under a heading |
| `progress`, `itemTimes`, `svg`, `formatter`, `ticks`, `random` | In `/runtime/parts.js` |

- **Everything must follow from `t`.** The video is recorded out of order by several browsers, so
  don't count frames or remember earlier ones. The clock, timers, `Math.random`, browser
  animations and the web are refused. `random(seed)` gives the same numbers every time.
- Put CSS in `style.css`, under the scene's `data-scene`. Use theme variables for text and
  backgrounds, so the scene works in every theme.
- The area above the captions is 1680 x 810 in a wide video, 940 x 1080 in a vertical one and
  940 x 810 in a square one. A drawing with a `viewBox` that's too wide is made smaller. To fill
  the space better, choose sizes from `scene.room`, as `night.js` in the example does.
- Scripts can share code with `import { plant } from "./plant.js"`.
- Never put text from a file or website into `innerHTML`. Use `scene.add`.
- Run `yolin frames <project> --scene thirst` and look at the pictures. It shows the scene after
  each cue, and reports mistakes and anything that doesn't depend only on the time. Then watch
  how it moves with `--at`, a few tenths of a second apart.

`${CLAUDE_PLUGIN_ROOT}/examples/custom-scenes/` has two complete scenes.

## Music

Usually, music is composed for each video, so there's nothing to license or credit. It builds up at the
start, changes when the scenes do, gets quieter while the voice speaks and ends with the video.

| Track | Sounds like | Good for |
|---|---|---|
| `calm` | Soft and slow (the default) | Anything |
| `warm` | Electric piano, medium pace | Personal stories |
| `upbeat` | Bright and quick, with a beat | Launches, demos |
| `focused` | Steady, a little serious | Code and how things work |
| `dreamy` | Slow bells, lots of echo | Ideas, slow scenes with pictures |
| `playful` | Marimba and finger snaps | Light or funny topics |
| `dramatic` | Dark strings, deep drums | Problems, big reveals |

- `tempo` is 50 to 150 beats a minute, and moves a little so that the music fits the video. Each
  track has its own.
- `energy` is `low` (never drums), `medium` or `high`. When people have to follow something hard,
  use `low`.
- `variation`, from 1 to 99, gives the same track another tune. Change it when the user likes the
  mood but not the melody.
- You can't hear the result, so say so, and let the user listen in the preview. When they can't
  choose, suggest two that fit the topic.

The user can also choose in the preview, with the **Music** menu: a track, a music file in `inputs/`
or none. That changes `music` in the storyboard, so read the file again before you edit it, and never
write back an older copy. A file chosen there has no `credit` yet, so ask about it.

To use the user's own music, put the file in `inputs/`:
`{"file": "inputs/song.mp3", "start": 12, "credit": "Song by Ada Fern, CC BY 4.0"}`. It gets as loud
as the composed tracks, and repeats if it's shorter than the video.

- `start` is where in the file to begin, in seconds, and `volume` works as usual. `track`, `tempo`,
  `energy` and `variation` don't go with a file.
- Ask where the music comes from, and whether they may use it in a video they post. Owning a song or
  paying to stream it isn't enough. Don't download music yourself.
- `yolin inspect` shows what the file says about its title, artist and license. Use it to write the
  `credit`, and show it to the user. Never guess a license. The credit goes in `description.txt`.

## Themes

| Theme | Look | Suits |
|---|---|---|
| `midnight` | Dark navy, blue and amber | Project walkthroughs, technical topics |
| `daylight` | White and light gray, one blue accent | Tutorials, product demos, light apps |
| `paper` | Warm off-white, serif headings, muted inks | Stories, blog explainers |
| `mono` | Black and white with yellow, square corners | High contrast, code, minimal videos |
| `aurora` | Dark with colorful gradients, livelier motion | Launches, YouTube |
| `slate` | Light gray with navy, small round corners | Blog posts, calm explainers |
| `starry-night` | Night blues with star gold and cream | Stories, talks, anything warm but dark |

The user's own themes work in the same way, and `yolin themes` lists them. Suggest one that fits
the content, and let the user choose. They can switch themes in the
preview without rebuilding anything. If a chart needs its colors told apart at a glance, avoid
`mono`, where they're yellow and shades of gray.

### Making a theme

When the user describes a look, shows a screenshot or names a website or brand, make a theme for
all their videos:

1. `yolin themes --new forest --like daylight` copies the closest theme, light or dark, to a file
   in `~/.config/yolin/themes/` and says where. Name it after the look, not the video.
2. Change the values in that file. Take colors from what the user gave you, and say which ones you
   chose yourself. Keep every variable. Other rules can follow them, as in `aurora.css`, but not
   animations or anything from the web.
3. `yolin themes --check forest` finds text that's hard to read, chart colors that look alike, also
   to color-blind people, and fonts that aren't on this computer. Fix everything it finds. Change
   how light or dark a color is before changing its hue, so it still looks like the brand.
4. Look at it with `yolin frames <project> --theme forest`, on a video with code, charts or
   pictures. Show the user, and use it by putting its name in the storyboard's `theme`.

An open preview shows changes to the file right away, and lists the theme in its **Theme** menu.
Fonts have to be on the computer already. Changing a theme changes every video that uses it, the
next time it's saved, so for one video use `style.css` instead. `yolin themes --remove forest`
deletes one: ask first, since videos that use it stop working until they get another theme.

## Narration the user records

The user can read the script themself. Yolin finds each sentence in the recording, so captions and
animations follow it. It happens on this computer, and needs a Mac with Apple Silicon.

The easiest way is **Read the script yourself** in the preview. It shows the script scene by scene, with a
button to record each one, and takes a file with the whole script too. It offers the download if it's
needed (about 1 GB, once, and nothing more if copied voices are set up). With files instead:

- `yolin narration --setup` gets the download. Tell the user the size and ask first.
- `yolin narration PROJECT --file FILE` matches a recording of the whole script. With `--scene ID`,
  it's of one scene, and the others stay as they were.
- `yolin narration PROJECT` lists what's recorded. `--use off` goes back to the voice, and keeps the
  recordings. `--remove ID` deletes the recording of a scene. Ask first, since there's no other copy.

Good to know:

- Settle the script before the user records it. A sentence matches by its `text`, so when you change
  one, `voice` reads it until it's recorded again. Tell the user which sentences those are, and don't
  change the words of a recorded sentence without asking.
- Mistakes are fine: when a sentence is said again, the last time counts. What's said between
  sentences is left out, and long pauses get shorter.
- It reports sentences that it didn't hear, and those that sounded different from the script. Ask
  whether to change the script or record again. It's sometimes the listening that's wrong.
- For one voice in the whole video, record every scene, or set `voice` to a copy of the user's voice.
- The recordings are in the video's `narration` folder. Never send them anywhere.

## The user's own voice

A video can be read in a voice copied from a recording. It all happens on this computer, and only
on a Mac with Apple Silicon. `yolin voices` lists the user's.

**Only copy the user's own voice, or that of someone who said yes to it.** Ask whose it is if you
don't know. Never copy a public figure, a voice from a video or call, or anyone who hasn't agreed,
whatever the reason. `--permission` says that you asked, so never add it by yourself.

1. `yolin voices --setup` downloads about 6 GB, once. Tell the user the size and ask first.
2. Ask for a recording of 15 to 30 seconds: one person, a quiet room, close to the microphone,
   talking the way the videos should sound, since the tone and pace are copied too. Give them
   something to read, with a question in it.
3. `yolin voices --new my-voice --recording FILE --words "What it says" --permission` keeps a copy
   in `~/.config/yolin/voices/`, and says what would make it better. Without `--words`, it listens
   and writes them down. Check them with the user, since wrong words make a worse copy.
4. `yolin voices my-voice --say "A sentence from their next video."` saves a sample. Let the user
   listen before using it. You can't hear it.
5. Put the name in the storyboard's `voice`. To use it for every new video, `yolin brands --voice my-voice`.

The user can do all of this in the preview too: the **Voice** menu has their voices and Yolin's
English ones, and **Add a voice** takes a recording from the microphone or a file, removes voices, and offers the
download if it's needed. Choosing a voice changes `voice` in the storyboard, so read the file again
before you edit it. A preview inside another app, such as Claude's own browser pane, usually can't
use the microphone, so there the page offers to open itself in the user's browser.

- A minute of narration takes one to two minutes the first time. After that, only scenes whose
  words changed are read again, since the sentences of a scene are read together to sound natural.
- Yolin reads each scene four times at once and keeps the reading that's most like the speaker, without
  wrong words, rushing or odd pauses. If a word still seems wrong, building prints "This may be read
  wrongly". Tell the user which ones to listen to. It's sometimes the listening that's wrong. Otherwise,
  set `say` on that sentence with a spelling that sounds right, or change the words with the user's OK.
- The length that `yolin script` estimates is for `af_heart`. Another voice can be slower.
- Never put a recording in a project, the plugin or anything shared. When the user posts a video,
  tell them that some sites ask to be told about voices made by AI, even one's own.
- `yolin voices --remove my-voice` deletes the recording that Yolin keeps. Ask first. To remove the
  download too, delete `~/.cache/yolin/own-voice`.

## The user's brands

A brand is a name, logo, message and links for closing screens, and the usual `theme`, `voice`,
`music` and `corner` for new videos. `yolin brands` lists them. Most people have one.

For a new video, write the brand's usual choices in the storyboard, unless the user asks for
something else or the video isn't for them. With more than one brand, use the one that fits what
they asked for, say which, and write it in `brand`, so the video keeps it. When there's none yet,
don't bring it up before their first video is done. Then offer to set one up:

`yolin brands --name "Ada Fern" --logo fern.png --links ada.example --message "Thanks for watching"`

- With the same command, only what you name changes. An empty text, or `--links` with nothing
  after it, removes a detail.
- `yolin brands knitting --name "Fern Knits"` makes another, or changes it if it's there. Without
  a brand's name, the command is about the usual one. `yolin brands knitting --usual` changes which
  one that is, for every video that has no `brand`.
- `yolin brands --remove knitting` deletes one, with its logo. Ask first, since videos that use it
  stop working until they get another.
- `--ring` puts a thin ring in the theme's color around a round logo. Use it when the logo is hard
  to see on the theme's background. A picture with a clear background works best.
- Ask before adding a logo, address or name that the user didn't give you for this.
- Show the user the closing screen in the preview before saying it's done.

A `closing` scene with no `props` shows the brand. Its `message` and `links` can be changed for
one video. One with a `name` is for somebody else, so it takes nothing from the user's brands, and
its `logo` is a file in `inputs`. Offer a closing scene for videos that will be posted, after the
`summary`, with one short sentence such as "Thanks for watching." The cue `links` brings in the
links. It stays 2.5 seconds after the last word, or as long as that sentence's `pause`. For
YouTube's own end screen, which needs 5 to 20 seconds, use a longer `pause`.

The user can do this in the preview too. The **Brand** menu is always there, and can create a brand.
Choosing one in a video that shows none adds a `closing` scene at the end, which says "Thanks for
watching." **None** takes out that scene and the corner logo, and brings the same words back if they
choose a brand again. **Brand options** has the closing scene, the corner logo and the brand's details.
So read the storyboard again before you edit it, and update `script.md` if a closing scene came or went.

Set `corner` only if the user wants the logo there all the time. It leaves during the closing scene.

Brands are kept in `~/.config/yolin/brands/`, only on the user's computer. Never copy them into the
plugin, an example or anything shared. Changing one changes the closing scene of every video that
uses it, the next time it's saved.

## Shapes

| Shape | Size | For |
|---|---|---|
| `wide` | 1920 x 1080 | YouTube, blog posts, presentations |
| `vertical` | 1080 x 1920 | YouTube Shorts, Reels, TikTok |
| `square` | 1080 x 1080 | Posts in social feeds |

Every component lays itself out for the shape. The user can switch in the preview, or save the
same storyboard in several shapes. Use `wide` unless they mention a phone or one of these
apps. When a video will be vertical or square:

- Keep code lines under about 45 characters, and diagrams to about six boxes with short labels.
- Zoom in on the part of a wide screenshot that matters, since the whole of it will be small.
- Keep headings under about 30 characters, so they fit on one line.
- Scenes with a lot in them shrink to fit. If the text gets small, split the scene in two.
- In a vertical video, the top and bottom stay empty on purpose: apps put their buttons there.

## Custom looks

The themes and components are starting points, not limits. When the user wants something to
look different ("make the line wider", "a bigger green number"), write CSS in the project's
`style.css`. It applies on top of the theme, to this video only. Don't tell the user that
something can't be changed because it has no field in the storyboard.

- Class names are in `${CLAUDE_PLUGIN_ROOT}/runtime/stage.css`: `.rule`, `.number`, `.label`,
  `.chip`, `.frame`, `.captions span` and so on. Colors and fonts are variables, listed in
  `runtime/themes/`.
- `[data-scene="readings"] .number` styles one scene, by its `id`. `[data-theme="daylight"]`
  styles one theme, and `[data-shape="vertical"]` one shape.
- The line under a title takes its length from `--rule-width`. `var(--text-width)` makes it
  as wide as the title.
- Animations set `transform` and `opacity`, so use `translate`, `scale`, margins or colors
  to adjust things that move.
- CSS animations and transitions are refused, because they wouldn't match between the
  preview and the saved video. Loading anything from the web is refused too.
- Sizes are in the shape's own pixels, such as 1920 x 1080 for `wide`. Keep the space for
  captions clear: the bottom 210 pixels, or 620 in a vertical video.

After each change, look at every scene it affects with `yolin frames`, in each theme and
shape the user plans to save.
Check for overflowing text, overlaps and colors that are hard to read.

## Saving

| Option | Choices | Default |
|---|---|---|
| `--theme` | `midnight`, `daylight`, `paper`, `mono`, `aurora`, `slate`, `starry-night`, or the user's own | The storyboard's theme |
| `--shape` | `wide`, `vertical`, `square` | The storyboard's shape |
| `--resolution` | `540p`, `720p`, `1080p`, `4k` | `1080p`, `720p` for a draft, or `540p` for a GIF |
| `--fps` | `15`, `30`, `60` | `30`, or `15` for a GIF or a draft |
| `--format` | `mp4`, `hevc`, `webm`, `gif`, `mov` | `mp4` |
| `--scene` | The `id` of one scene | The whole video |
| `--from`, `--to` | Seconds | The whole video |
| `--preset` | One or more names | None |
| `--extras` | Makes what `yolin publish` does too | Off |
| `--quality` | `draft` (720p and 15 fps, unless you choose others), `standard`, `high` | `standard` |
| `--captions` | `both`, `burned`, `srt`, `off` | `both` |
| `--music` | `on`, `quieter` (half as loud), `off` | `on` |

A preset is a named set of these choices. `yolin presets` lists them: `youtube`, `blog`, `shorts`
and the user's own. `yolin render <project> --preset youtube blog` saves the video once for each,
checks each one, and makes the extras if a preset has them. Anything chosen by hand comes on top.
When the user keeps asking for the same choices, offer to keep them for all their videos, such as
`yolin presets --save my-blog --theme paper --captions burned --about "Posts on my blog"`. Before
saving a wide video as `shorts`, look at it in that shape with `yolin frames --shape vertical`.

- `mp4` plays everywhere, so use it unless there's a reason not to. `hevc` is a smaller file for
  newer devices, and `webm` is for web pages.
- `gif` is silent, plays by itself and starts again. Its first picture is how it ends, since that's
  what shows where GIFs don't play. Keep GIFs under about 20 seconds: a whole video can take 40 MB.
- `mov` has a clear background, to put over something else in a video editor. Files are very large.
  Text in light colors can be hard to read over a bright picture, so ask what goes behind it.
- For a highlight clip, pick the scene that makes sense by itself and shows the most, such as a
  before and after, and save it with `--scene`. It comes without the scenes around it. `--from`
  and `--to` keep them, so choose times between sentences.
- The final check is only for whole videos with sound and a background. Look at a few frames of
  anything else yourself, for private details too.

## Posting it

`yolin publish <project>` writes three files in `out/publish/`, and lists what to look at first:

- `thumbnail.jpg`, in 4K and small enough for YouTube. By default it's the first scene, with
  larger text and no captions.
- `description.txt`, to paste under the video: the storyboard's `description`, the chapters and any
  music credit.
- `transcript.md`, the narration under the name of each chapter, for a blog post.

Before running it:

- Give a `chapter` to the first scene and to each one that starts a new part, in a few words.
  YouTube needs at least three chapters, of 10 seconds or more each. Otherwise they're left out
  of the description, and the command says why. A video under 30 seconds can't have any.
- Write the `description`: two or three sentences in the user's own voice that say only what the
  video says, then any links. Ask for links you don't have. Use no `<` or `>`.
- Write a `thumbnail` with 3 to 6 words, not the whole title, and one picture if there's a good
  one: `{"component": "title", "props": {"heading": "Can AI read this?", "media": "inputs/chart.png"}}`.
  Never promise something the video doesn't show. Any component works, and a scene of its own
  (`custom`) can look like anything. `[data-scene="thumbnail"]` styles it in `style.css`.

Look at the thumbnail, also at a small size. YouTube covers its bottom right corner with the
video's length. Show the user the thumbnail and the description, and let them change either.
They post the video themselves. The `.srt` file from saving goes in YouTube's subtitles. If the
video already has captions in the picture, viewers who turn on subtitles see both, so offer to
save it with `--captions srt` instead.
