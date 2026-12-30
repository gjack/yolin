// The "Save as video" panel in the preview. The server does the work (yolin/save.py).

import { element } from "./parts.js";

const TITLES = { youtube: "YouTube", blog: "Blog", shorts: "Shorts" };
const LABELS = {
  format: { mp4: "MP4, plays everywhere", hevc: "MP4, smaller (HEVC)", webm: "WebM, for web pages", gif: "GIF, silent", mov: "MOV, clear background" },
  resolution: { "540p": "540p", "720p": "720p", "1080p": "1080p", "4k": "4K" },
  fps: { 15: "15 a second", 30: "30 a second", 60: "60 a second, smoother" },
  quality: { draft: "Draft, a quick check", standard: "Standard", high: "High, larger file" },
  captions: { both: "In the picture and a file", burned: "In the picture", srt: "In a separate file", off: "None" },
  music: { on: "As in the preview", quieter: "Quieter", off: "Off" },
};
const NAMES = { format: "Format", resolution: "Size", fps: "Frames", quality: "Quality", theme: "Theme", shape: "Shape", captions: "Captions", music: "Music in this file" };
const USUAL = { format: "mp4", resolution: "1080p", fps: "30", quality: "standard", captions: "both", music: "on" };

const title = (name) => TITLES[name] ?? (name[0].toUpperCase() + name.slice(1)).replaceAll("-", " ");
const size = (bytes) => (bytes >= 1e5 ? ` (${(bytes / 1e6).toFixed(1)} MB)` : "");

async function ask(path, body) {
  const request = body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const answer = await (await fetch(path, request)).json();
  if (answer.error) throw new Error(answer.error);
  return answer;
}

function field(name, control) {
  const label = element("label", "field");
  label.append(element("span", "", name), control);
  return label;
}

function menu(options) {
  const select = element("select");
  select.append(...options.map(([value, text]) => new Option(text, value)));
  return select;
}

function button(text, action, kind = "") {
  const el = element("button", kind, text);
  el.type = "button";
  el.onclick = action;
  return el;
}

// page has now(), timeline(), look() and names(id), which say what the preview is showing.
export function createPanel(root, opener, page) {
  const problem = element("p", "problem");
  problem.setAttribute("role", "alert");
  const tell = (error = "") => {
    problem.textContent = error.message ?? error;
    problem.hidden = !problem.textContent;
  };
  const attempt = (action) => async () => {
    tell();
    try {
      await action();
    } catch (error) {
      tell(error instanceof TypeError ? "The preview server has stopped." : error);
    }
  };

  // Presets, or choices made one by one
  const chips = element("div", "chips");
  const about = element("p", "about");
  const controls = {};
  const grid = element("div", "fields");
  const keep = element("div", "keep");
  let presets = [];

  // What to save
  const part = menu([["", "The whole video"]]);
  const from = element("input"), to = element("input");
  const times = element("div", "times");
  for (const [input, name] of [[from, "From"], [to, "To"]]) {
    Object.assign(input, { type: "number", min: 0, step: 0.1 });
    const here = button("Now", () => (input.value = page.now().toFixed(1)));
    here.title = "Use the moment the preview is showing";
    times.append(field(`${name} (seconds)`, input), here);
  }
  const extras = element("input");
  extras.type = "checkbox";
  let wanted = false; // whether the extras were asked for, apart from any preset
  extras.onchange = () => (wanted = extras.checked);
  const withExtras = element("label", "check");
  withExtras.append(extras, " Also make a thumbnail, a description and a transcript");

  const go = button("Save", attempt(async () => {
    const chosen = selected();
    const [kind, scene] = part.value.split(":");
    const number = (input) => (input.value === "" ? null : Number(input.value));
    await ask("/save", {
      presets: chosen.map(({ name }) => name),
      choices: chosen.length ? {} : choices(),
      part: kind === "scene" ? { scene } : kind === "times" ? { start: number(from), end: number(to) } : {},
      extras: extras.checked,
    });
    // What the server says next can take a moment, so don't leave the last result showing.
    update({ running: true, stopping: false, step: "Getting ready", done: 0, total: 0, results: [], error: null });
    progress.scrollIntoView({ block: "nearest" });
  }), "main");

  const progress = element("div", "progress");
  const step = element("p");
  step.setAttribute("role", "status");
  const bar = element("progress");
  const stop = button("Stop", attempt(() => ask("/save/stop", { stop: true })));
  const results = element("div", "results");
  progress.append(step, bar, stop, results);
  progress.hidden = true;

  const selected = () => presets.filter(({ name }) => chips.querySelector(`input[value="${name}"]`)?.checked);
  function choices() {
    const made = Object.fromEntries(Object.entries(controls).filter(([, { disabled }]) => !disabled).map(([key, { value }]) => [key, value]));
    if (made.fps) made.fps = Number(made.fps);
    return made;
  }

  // Leave out what doesn't go together, and say what a preset does.
  function refresh() {
    const chosen = selected();
    grid.hidden = keep.hidden = chosen.length > 0;
    about.textContent = chosen.map((p) => `${title(p.name)}: ${p.about ?? describe(p)}.`).join(" ") || "Choose one or more, or make your own choices:";
    go.textContent = chosen.length > 1 ? `Save ${chosen.length} versions` : "Save";
    times.hidden = part.value !== "times";
    const gif = controls.format.value === "gif", draft = controls.quality.value === "draft";
    controls.fps.querySelector('[value="60"]').disabled = gif;
    if (gif && controls.fps.value === "60") controls.fps.value = "30";
    controls.fps.disabled = controls.resolution.disabled = draft && !gif;
    controls.quality.disabled = controls.music.disabled = gif;
    extras.disabled = chosen.some((p) => p.extras);
    extras.checked = extras.disabled || wanted;
  }

  const describe = (p) => Object.entries(p.choices).map(([key, value]) => (LABELS[key]?.[value] ?? title(String(value)))).join(", ") || "The usual choices";

  function drawChips(list) {
    const before = selected().map(({ name }) => name);
    presets = list;
    chips.replaceChildren(...list.map(({ name }) => {
      const label = element("label", "chip"), box = element("input");
      Object.assign(box, { type: "checkbox", value: name, checked: before.includes(name), onchange: refresh });
      label.append(box, title(name));
      return label;
    }));
    refresh();
  }

  function build() {
    for (const key of Object.keys(NAMES)) {
      const options = LABELS[key] ? Object.entries(LABELS[key]) : page.names(key).map((name) => [name, title(name)]);
      controls[key] = menu(options);
      if (USUAL[key]) controls[key].value = USUAL[key];
      controls[key].onchange = () => {
        // A GIF has its own usual size and speed.
        if (key === "format") {
          const gif = controls.format.value === "gif";
          controls.resolution.value = gif ? "540p" : USUAL.resolution;
          controls.fps.value = gif ? "15" : USUAL.fps;
        }
        refresh();
      };
      grid.append(field(NAMES[key], controls[key]));
    }
    part.onchange = refresh;
    const name = element("input");
    Object.assign(name, { type: "text", placeholder: "my-blog", maxLength: 40 });
    keep.append(field("Keep these choices as a preset called", name), button("Keep", attempt(async () => {
      drawChips((await ask("/presets", { name: name.value.trim(), choices: { ...choices(), extras: extras.checked } })).presets);
      name.value = "";
    })));
    const last = element("div", "last");
    last.append(withExtras, go);
    root.replaceChildren(element("h2", "", "Save as video"), chips, about, grid, keep, field("What to save", part), times, last, problem, progress);
    tell();
  }

  opener.onclick = attempt(async () => {
    if (!root.children.length) {
      if (!page.timeline()) return;
      build();
    }
    root.hidden = !root.hidden;
    opener.setAttribute("aria-expanded", String(!root.hidden));
    if (root.hidden) return;
    controls.theme.replaceChildren(...page.names("theme").map((name) => new Option(title(name), name))); // there can be new ones
    Object.entries(page.look()).forEach(([key, value]) => (controls[key].value = value)); // save what's showing
    const before = part.value;
    part.replaceChildren(new Option("The whole video", ""), new Option("From one time to another", "times"),
      ...page.timeline().scenes.map(({ id }) => new Option(`Only the scene "${id}"`, `scene:${id}`)));
    part.value = [...part.options].some(({ value }) => value === before) ? before : "";
    drawChips((await ask("/presets")).presets);
    root.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });

  function drawResult({ name, extras: extra, files, notes, picture, seconds }) {
    const box = element("div", "result");
    box.append(element("h3", "", extra ? "To go with it" : `${name ? title(name) : "Video"}, saved in ${seconds} seconds`));
    const list = element("ul");
    list.append(...files.map((file) => {
      const link = element("a", "", file.path.replace(/^out\//, ""));
      Object.assign(link, { href: `/project/${file.path.split("/").map(encodeURIComponent).join("/")}`, target: "_blank" });
      const item = element("li");
      item.append(link, size(file.size));
      return item;
    }));
    // The last line of a check says where its picture is, which is shown instead.
    box.append(list, ...notes.filter((note) => !note.startsWith("  Saved ")).map((note) => element("p", "note", note.trim())));
    if (picture) {
      const img = element("img");
      Object.assign(img, { src: `/project/${picture.split("/").map(encodeURIComponent).join("/")}?${Date.now()}`, alt: "What the check found, with red boxes around it" });
      box.append(img);
    }
    return box;
  }

  let drawn = "";
  let began = 0, stepNow = "";
  function update(state) {
    opener.hidden = !state;
    if (!state || drawn === JSON.stringify(state)) return;
    drawn = JSON.stringify(state);
    go.disabled = state.running;
    progress.hidden = !state.running && !state.results.length && !state.error;
    bar.hidden = stop.hidden = !state.running;
    stop.disabled = state.stopping;
    if (state.step !== stepNow) [stepNow, began] = [state.step, Date.now()];
    if (state.total) [bar.max, bar.value] = [state.total, state.done];
    else bar.removeAttribute("value");
    const share = state.done / state.total;
    const left = share > 0.05 && Date.now() - began > 3000 ? (Date.now() - began) / 1000 * (1 / share - 1) : 0;
    step.textContent = state.stopping ? "Stopping…"
      : state.running ? `${state.step}…${left ? ` about ${left > 90 ? `${Math.round(left / 60)} minutes` : `${Math.max(5, Math.round(left / 5) * 5)} seconds`} left` : ""}`
      : state.error ? (state.error === "Stopped" ? "Stopped. Anything finished before that is still there." : state.error) : "All saved.";
    step.classList.toggle("error", Boolean(state.error) && state.error !== "Stopped");
    results.replaceChildren(...state.results.map(drawResult));
    if (!state.running && state.results.length) results.append(button("Open the folder", attempt(() => ask("/save/reveal", { open: true }))));
  }

  return { update };
}
