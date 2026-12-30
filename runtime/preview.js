// The live preview: plays the same stage page that the recorder captures.

import { title } from "./parts.js";
import { createPanel } from "./save-panel.js";
import { createVoicePanel } from "./voice-panel.js";

const $ = (id) => document.getElementById(id);
const audio = new Audio();
let player;
let version;
let reloading = false;
let problem = ""; // why the current build can't be shown
let changing = ""; // what went wrong with the last change of voice, music or brand
let playOn = false; // keep playing when the new voice, music or brand arrives

const clock = (t) => `${Math.floor(t / 60)}:${(t % 60).toFixed(1).padStart(4, "0")}`;

const panel = createPanel($("save"), $("open-save"), {
  now: () => audio.currentTime,
  timeline: () => player?.timeline,
  look: () => ({ theme: $("theme").value, shape: $("shape").value }),
  names: (id) => [...$(id).options].map(({ value }) => value),
});

const voicePanel = createVoicePanel($("add-voice"), $("open-voice"), {
  added: (answer) => fillVoice(answer),
  use: (name) => { $("voice").value = name; return choose("voice", fillVoice); },
});

function show(message, isError = false) {
  $("message").hidden = !message;
  $("message").textContent = message;
  $("message").classList.toggle("error", isError);
}

function drawTimeline({ scenes, duration }) {
  const percent = (t) => `${(t / duration) * 100}%`;
  $("scenes").replaceChildren(...scenes.map((scene) => {
    const el = document.createElement("span");
    el.textContent = scene.id;
    el.style.left = percent(scene.start);
    el.style.width = percent(scene.end - scene.start);
    return el;
  }));
  $("ticks").replaceChildren(...scenes.flatMap((scene) => scene.sentences).map((sentence) => {
    const el = document.createElement("i");
    el.style.left = percent(sentence.start);
    return el;
  }));
  $("scrubber").max = duration;
}

function update() {
  if (!player) return;
  const t = Math.min(audio.currentTime, player.duration);
  player.seek(t, { playing: !audio.paused }).catch((error) => (problem = error.message));
  if (document.activeElement !== $("scrubber") || !audio.paused) $("scrubber").value = t;
  $("scrubber").setAttribute("aria-valuetext", clock(t));
  $("clock").textContent = `${clock(t)} / ${clock(player.duration)}`;
  const index = player.timeline.scenes.findLastIndex((scene) => t >= scene.start);
  $("where").textContent = `Scene ${index + 1}: ${player.timeline.scenes[index].id}`;
  [...$("scenes").children].forEach((el, i) => el.classList.toggle("current", i === index));
}

function tick() {
  update();
  if (!audio.paused) requestAnimationFrame(tick);
}

// Load the current build, staying at the same moment.
async function load() {
  const time = audio.currentTime || 0;
  audio.pause();
  const blob = await (await fetch("/project/cache/audio.wav")).blob();
  const theme = $("theme").dataset.chosen ?? "";
  const shape = $("shape").dataset.chosen ?? "";
  const loaded = new Promise((resolve) => ($("stage").onload = resolve));
  $("stage").src = `/runtime/stage.html?theme=${theme}&shape=${shape}&captions=${$("captions").checked ? 1 : 0}`;
  await loaded;
  player = await $("stage").contentWindow.yolinReady;
  URL.revokeObjectURL(audio.src);
  await new Promise((resolve, reject) => {
    audio.onloadedmetadata = resolve;
    audio.onerror = () => reject(new Error("Can't play the soundtrack"));
    audio.src = URL.createObjectURL(blob);
  });
  audio.currentTime = Math.min(time, player.duration);
  document.title = `${player.timeline.title} · Yolin preview`;
  if (!theme) $("theme").value = player.timeline.theme;
  $("shape").value = player.shape.name;
  $("screen").style.setProperty("--ratio", player.shape.width / player.shape.height);
  drawTimeline(player.timeline);
  update();
}

function fill(select, names) {
  if ([...select.options].map(({ value }) => value).join() === names.join()) return;
  const now = select.value;
  select.replaceChildren(...names.map((name) => new Option(title(name), name)));
  if (names.includes(now)) select.value = now;
  else delete select.dataset.chosen; // it's been removed
}

const group = (label, options) => {
  const el = document.createElement("optgroup");
  el.label = label;
  el.append(...options);
  return el;
};

async function fillVoice(asked) {
  const { chosen, groups, yours, error } = asked ?? await (await fetch("/voice")).json();
  if (error) return;
  const every = [...(yours.length ? [{ name: "Yours", voices: yours }] : []), ...groups];
  if (!every.some(({ voices }) => voices.includes(chosen))) every.push({ name: "Other", voices: [chosen] });
  $("voice").replaceChildren(...every.map(({ name, voices }) =>
    group(name, voices.map((voice) => new Option(title(voice.replace(/^[a-z]{2}_/, "")), voice)))));
  $("voice").value = chosen;
}

async function fillMusic(asked) {
  const { chosen, files, moods, error } = asked ?? await (await fetch("/music")).json();
  if (error) return; // the storyboard needs fixing, and the page already says so
  const help = new Option("Add a music file to the inputs folder", "");
  help.disabled = true;
  $("music").replaceChildren(
    group("Moods", moods.map(({ name, about }) => new Option(`${name[0].toUpperCase()}${name.slice(1)}: ${about}`, `track:${name}`))),
    group("Your files", files.length ? files.map((name) => new Option(name.replace(/^inputs\//, ""), `file:${name}`)) : [help]),
    new Option("No music", "none"),
  );
  $("music").value = chosen;
}

// There's only something to choose with two brands or more, in a video that shows one.
async function fillBrand(asked) {
  const { chosen, brands, used, error } = asked ?? await (await fetch("/brand")).json();
  if (error) return;
  const shown = used && brands.length > 1;
  const same = (name) => brands.filter((brand) => brand.name === name).length > 1;
  $("brand").replaceChildren(...brands.map(({ id, name }) => new Option(same(name) ? `${name} (${id})` : name, id)));
  $("brand").value = chosen;
  $("brand").parentElement.hidden = !shown;
  $("hint").firstElementChild.textContent = shown ? "voice, music and brand" : "voice and music";
}

// Pick up changes to the storyboard as they're saved.
async function watch() {
  if (reloading) return;
  reloading = true;
  try {
    const status = await (await fetch("/status")).json();
    fill($("theme"), status.themes);
    fill($("shape"), status.shapes);
    if (!$("music").options.length || (status.version && status.version !== version)) await Promise.all([fillVoice(), fillMusic(), fillBrand()]);
    $("voice").disabled = $("music").disabled = $("brand").disabled = Boolean(status.saving?.running);
    if (status.version && status.version !== version) {
      version = status.version;
      problem = "";
      await load().catch((error) => (problem = error.message));
      if (playOn && player) audio.play().catch(() => {});
      playOn = false;
    }
    panel.update(status.saving);
    const error = (status.error ?? problem) || changing;
    show(error || (!status.building ? "" : status.reading ? `Reading the sentences: ${status.reading[0]} of ${status.reading[1]}…` : "Updating…"), Boolean(error));
  } catch (error) {
    show(error instanceof TypeError ? "The preview server has stopped." : error.message, true);
  } finally {
    reloading = false;
  }
}

function toggle() {
  if (!player) return;
  if (!audio.paused) return audio.pause();
  if (audio.currentTime >= player.duration - 0.05) audio.currentTime = 0;
  audio.play().catch((error) => show(error.message, true));
}

audio.onplay = () => { $("play").textContent = "Pause"; tick(); };
audio.onpause = () => { $("play").textContent = "Play"; update(); };
audio.onseeked = update;
$("play").onclick = toggle;
$("scrubber").oninput = () => { audio.currentTime = Number($("scrubber").value); };
$("captions").onchange = () => player?.captions.setVisible($("captions").checked);
$("theme").onchange = () => {
  $("theme").dataset.chosen = $("theme").value;
  player?.setTheme($("theme").value);
};
// Scenes are laid out for their shape, so start again in the new one.
$("shape").onchange = () => {
  $("shape").dataset.chosen = $("shape").value;
  version = null;
  watch();
};
// These choices are written in the storyboard, so the video is built again.
async function choose(what, refill) {
  playOn = !audio.paused;
  try {
    const answer = await (await fetch(`/${what}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ [what]: $(what).value }),
    })).json();
    changing = answer.error ?? "";
    if (changing) playOn = false;
    await refill(answer.error ? undefined : answer);
    show(changing || `Changing the ${what}…`, Boolean(changing));
  } catch {
    playOn = false; // the page says when the server has stopped
  }
}
$("voice").onchange = () => choose("voice", fillVoice);
$("music").onchange = () => choose("music", fillMusic);
$("brand").onchange = () => choose("brand", fillBrand);
addEventListener("keydown", (event) => {
  if (event.target.closest("button, select, summary, textarea, audio, input:not(#scrubber)")) return;
  if (event.key === " ") { event.preventDefault(); toggle(); }
});

await watch();
setInterval(watch, 1000);
