// The live preview: plays the same stage page that the recorder captures.

const $ = (id) => document.getElementById(id);
const audio = new Audio();
let player;
let version;
let reloading = false;
let problem = ""; // why the current build can't be shown

const clock = (t) => `${Math.floor(t / 60)}:${(t % 60).toFixed(1).padStart(4, "0")}`;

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
  const loaded = new Promise((resolve) => ($("stage").onload = resolve));
  $("stage").src = `/runtime/stage.html?theme=${theme}&captions=${$("captions").checked ? 1 : 0}`;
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
  drawTimeline(player.timeline);
  update();
}

// Pick up changes to the storyboard as they're saved.
async function watch() {
  if (reloading) return;
  reloading = true;
  try {
    const status = await (await fetch("/status")).json();
    if (!$("theme").options.length) $("theme").append(...status.themes.map((t) => new Option(t[0].toUpperCase() + t.slice(1), t)));
    if (status.version && status.version !== version) {
      version = status.version;
      problem = "";
      await load().catch((error) => (problem = error.message));
    }
    const error = status.error ?? problem;
    show(error || (status.building ? "Updating…" : ""), Boolean(error));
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
addEventListener("keydown", (event) => {
  if (event.target.closest("button, select, input[type=checkbox]")) return;
  if (event.key === " ") { event.preventDefault(); toggle(); }
});

await watch();
setInterval(watch, 1000);
