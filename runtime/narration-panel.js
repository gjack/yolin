// The "Read the script yourself" panel in the preview: the script, one scene at a time. The server matches what's
// recorded to its sentences (yolin/narration.py), on this computer.

import { ask, element, title } from "./parts.js";
import { createRecorder, isBlocked } from "./recorder.js";
import { button } from "./save-panel.js";
import { hidden } from "./voice-panel.js";

const LONGEST = 180; // seconds for a scene
const MANY = 10; // scenes, above which their names don't fit in a row
const STATES = { recorded: "Recorded", part: "Partly recorded", changed: "Words changed, record again", none: "Not recorded" };

// page has changed(), called when there's something new to hear, quiet(), which stops
// the video, and show(id), which goes to a scene in it.
export function createNarrationPanel(root, opener, page) {
  const recorder = createRecorder();
  let busy = null; // the scene that's being recorded or matched
  let blocked = false;
  let notes = {}; // what to say about each scene's last recording
  let drawn = "";
  let known; // what the server last said
  let current = null; // the scene that's showing
  let whole = false; // the whole script instead, to read it through

  const problem = hidden(element("p", "problem"));
  problem.setAttribute("role", "alert");
  const status = hidden(element("p", "note"));
  status.setAttribute("role", "status");
  const tell = (error = "") => {
    problem.textContent = error instanceof TypeError ? "The preview server has stopped." : error.message ?? error;
    problem.hidden = !problem.textContent;
  };
  const say = (text = "") => {
    status.textContent = text;
    status.hidden = !text;
  };
  const attempt = (action) => async () => {
    tell();
    try {
      await action();
    } catch (error) {
      tell(error);
    }
  };

  const download = button("Download (about 1 GB)", attempt(async () => {
    await ask("/voice/setup", { only: "listener" });
    await refresh();
  }), "main");
  const setup = hidden(element("div", "steps"), element("p", "", "Matching your recording to the script needs an extra download, once. Everything then happens on this computer."), download);

  const elsewhere = button("Record in your browser", attempt(async () => {
    await ask("/voice/open", { page: "narration" });
    say("Carry on in the page that opened in your browser. What you record shows up here too.");
  }), "main");
  const blockedNote = hidden(element("div", "steps"), element("p", "note", "The microphone is blocked here, so recording needs your usual browser. If this is your usual browser, allow the microphone for this page and load it again."), elsewhere);

  const picker = element("input");
  picker.type = "file";
  picker.accept = "audio/*,video/*,.aifc,.m4a,.caf";
  picker.hidden = true;
  picker.setAttribute("aria-label", "Recording of the whole script");
  picker.onchange = () => {
    if (picker.files[0]) send(picker.files[0], null);
    picker.value = "";
  };
  const choose = button("Choose a file with the whole script", () => picker.click());
  const about = element("p");
  const count = element("p", "note");
  const wholeScript = button("Show the whole script", () => {
    whole = !whole;
    redraw();
    wholeScript.focus();
  });
  const bar = element("div", "bar");
  bar.append(count, wholeScript);
  const steps = element("ol", "scenes");
  steps.setAttribute("aria-label", "Scenes");
  const list = element("div", "script");
  const player = new Audio();
  const main = hidden(element("div", "steps"), about, blockedNote, bar, steps, list, choose, picker);
  root.append(element("h2", "", "Read the script yourself"), setup, main, status, problem);

  function stopPlaying() {
    player.pause();
    list.querySelectorAll("[data-listen]").forEach((el) => (el.textContent = "Listen"));
  }

  const needsLook = (scene) => Boolean(notes[scene.id]) || scene.state === "part" || scene.state === "changed";
  const words = (scene) => element("p", "words", scene.sentences.map((sentence) => sentence.text).join(" "));

  // Show another scene, here and in the video. pick finds what gets the focus, since everything is drawn again.
  function go(id, pick) {
    if (busy || recorder.active) return;
    tell();
    current = id;
    whole = false;
    redraw();
    page.show(id);
    const found = pick?.();
    (found && !found.disabled ? found : list.querySelector("button"))?.focus({ preventScroll: true });
  }
  const redraw = () => {
    drawn = "";
    draw(known);
  };

  function draw(answer) {
    const { scenes, voice, on } = answer;
    const now = JSON.stringify([scenes, voice, on, busy, blocked, notes, current, whole]);
    if (now === drawn || recorder.active) return;
    drawn = now;
    known = answer;
    stopPlaying();
    // Start at the first one that needs recording
    if (!scenes.some(({ id }) => id === current)) current = (scenes.find((scene) => scene.state !== "recorded") ?? scenes[0]).id;
    const done = scenes.filter(({ state }) => state === "recorded").length;
    const reader = title(voice.replace(/^[a-z]{2}_/, ""));
    about.textContent = "Read each scene aloud, the way you'd say it. The captions and animations follow you. If you make a mistake, just say that sentence again. "
      + (done < scenes.length ? `Scenes you don't record are read by ${reader}.` : on ? "Every scene is in your voice." : "Every scene is recorded. Choose Your recording in the Voice menu to use it.");
    count.textContent = `${done} of ${scenes.length} scenes recorded`;
    wholeScript.textContent = whole ? "Show one scene at a time" : "Show the whole script";
    steps.replaceChildren(...scenes.map((scene, i) => {
      const look = needsLook(scene);
      const mark = look ? "!" : scene.state === "recorded" ? "✓" : "○";
      const step = button(`${mark} ${scenes.length > MANY ? i + 1 : scene.id}`, () => go(scene.id, () => steps.children[i].firstChild), look ? "look" : scene.state);
      step.title = scene.id;
      step.setAttribute("aria-label", `Scene ${i + 1}, ${scene.id}: ${look ? "Needs another look" : STATES[scene.state]}`);
      if (scene.id === current && !whole) step.setAttribute("aria-current", "step");
      step.disabled = Boolean(busy);
      const item = element("li");
      item.append(step);
      return item;
    }));
    const at = scenes.findIndex(({ id }) => id === current);
    list.replaceChildren(...(whole ? scenes.map((scene) => {
      const row = element("div", "line");
      const name = button(scene.id, () => go(scene.id), "link");
      name.title = "Go to this scene";
      row.append(name, words(scene));
      return row;
    }) : [card(scenes, at)]));
    choose.disabled = wholeScript.disabled = Boolean(busy);
  }

  function card(scenes, at) {
    const scene = scenes[at];
    const row = element("div", `scene ${scene.state}`);
    row.dataset.scene = scene.id;
    const head = element("p", "head");
    head.append(element("strong", "", scene.id), element("span", "note", busy === scene.id ? "Matching it to the script…" : STATES[scene.state]));
    const buttons = element("div", "ways");
    const record = button(scene.state === "none" ? "Record" : "Record again", () => (recorder.active ? recorder.stop() : start(scene.id, row, record)), scene.state === "recorded" ? "" : "main");
    record.setAttribute("aria-label", `${record.textContent}: ${scene.id}`);
    record.disabled = Boolean(busy);
    if (!blocked) buttons.append(record);
    if (scene.state !== "none") {
      const listen = button("Listen", () => {
        const playing = listen.textContent === "Stop";
        stopPlaying();
        if (playing) return;
        page.quiet();
        player.src = `/project/narration/${scene.id}.wav?${Date.now()}`;
        player.onended = stopPlaying;
        player.play().catch(tell);
        listen.textContent = "Stop";
      });
      listen.dataset.listen = "";
      const remove = button("Remove", attempt(async () => {
        delete notes[scene.id];
        draw(await ask("/narration/remove", { scene: scene.id }));
        page.changed();
      }));
      remove.setAttribute("aria-label", `Remove the recording of ${scene.id}`);
      listen.disabled = remove.disabled = Boolean(busy);
      buttons.append(listen, remove);
    }
    const move = element("div", "ways move");
    for (const [text, to] of [["Previous", scenes[at - 1]], ["Next", scenes[at + 1]]]) {
      const el = button(text, () => go(to.id, () => list.querySelector(`[data-move="${text}"]`)));
      el.dataset.move = text;
      el.disabled = !to || Boolean(busy);
      move.append(el);
    }
    const below = element("div", "below");
    below.append(buttons, move);
    row.append(head, words(scene));
    for (const note of notes[scene.id] ?? []) row.append(element("p", "warning", note));
    row.append(below);
    return row;
  }

  async function start(id, row, record) {
    tell();
    stopPlaying();
    page.quiet();
    recorder.forget();
    main.querySelectorAll("button").forEach((el) => (el.disabled = true));
    say("Waiting for the microphone. Allow it if you're asked.");
    const meter = element("meter");
    meter.setAttribute("aria-label", "How loud you are");
    const live = element("div", "live");
    live.append(element("strong", "", "Recording. Read the text above, then press Stop."), meter);
    let file;
    try {
      file = await recorder.record({
        longest: LONGEST,
        began() {
          say();
          record.disabled = false;
          record.classList.add("recording");
          record.setAttribute("aria-label", `Stop recording ${id}`);
          row.classList.add("now");
          row.lastChild.before(live);
        },
        tick(seconds, loudness) {
          record.textContent = `Stop (${seconds} s)`;
          meter.value = loudness;
        },
      });
    } catch {
      say();
      blocked = true;
      return refresh();
    }
    if (file) await send(file, id);
    else await refresh(true);
  }

  // Without a scene, it's the whole script.
  async function send(file, id) {
    tell();
    stopPlaying();
    busy = id ?? "everything";
    say(id ? "" : "Matching the recording to the script. This can take a minute…");
    let failed;
    try {
      await refresh(true);
      const { report } = await ask(`/narration/recording${id ? `?scene=${id}` : ""}`, file);
      const told = new Set(report.map(({ scene }) => scene));
      told.forEach((scene) => delete notes[scene]);
      for (const { scene, text, found, heard } of report) {
        if (!found) (notes[scene] ??= []).push(`Not heard: "${text}"`);
        else if (heard) (notes[scene] ??= []).push(`The script says "${text}" It sounded like "${heard}"`);
      }
      page.changed();
    } catch (error) {
      failed = error;
    }
    busy = null;
    say();
    await refresh(true);
    if (failed) tell(failed);
    if (!id) return;
    // When it went well, the next step is to go on. Otherwise, it's to record it again.
    const next = list.querySelector('[data-move="Next"]');
    (failed || notes[id] || next?.disabled ? list.querySelector("button") : next)?.focus({ preventScroll: true });
  }

  async function refresh(again = false) {
    if (root.hidden || recorder.active) return;
    if (again) drawn = "";
    const answer = await ask("/narration");
    setup.hidden = !answer.possible || answer.ready;
    main.hidden = !answer.possible || !answer.ready;
    if (!answer.possible) return say("Matching a recording to the script needs a Mac with Apple Silicon.");
    const { running, step, error } = answer.setup;
    download.hidden = running;
    if (running) {
      say(`${step}… This can take a while. You can keep using the preview.`);
      setTimeout(() => refresh().catch(tell), 1000);
    } else if (!answer.ready) {
      say();
      if (error) tell(error);
    } else if (!main.dataset.shown) {
      main.dataset.shown = "yes";
      say();
    }
    blockedNote.hidden = !blocked;
    draw(answer);
  }

  opener.onclick = attempt(async () => {
    root.hidden = !root.hidden;
    opener.setAttribute("aria-expanded", String(!root.hidden));
    if (root.hidden) {
      recorder.forget();
      recorder.stop();
      return stopPlaying();
    }
    blocked = await isBlocked();
    current = null;
    whole = false;
    await refresh(true);
    if (current) page.show(current);
    root.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });
  if (location.hash === "#narration") opener.click();

  return { refresh: () => refresh().catch(() => {}) };
}
