// The "Add a voice" panel in the preview. The server does the work (yolin/choose.py), all on this computer.

import { ask, element, title } from "./parts.js";
import { button, field } from "./save-panel.js";

const LONGEST = 38; // seconds
const TO_READ = "Last weekend, I finally fixed something that had been bothering me for months. It turned out to be one small setting, "
  + "hidden where nobody would think to look. Have you ever had that happen? I tried three different ideas, and the last one worked. "
  + "So today, I'll show you what went wrong, how I found it, and what I'd do differently next time.";

function hidden(el, ...inside) {
  el.append(...inside);
  el.hidden = true;
  return el;
}

// page has added(answer), called when there's a new voice, and use(name), which puts it in the video.
export function createVoicePanel(root, opener, page) {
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

  // The extra download, which is only needed once
  const download = button("Download (about 6 GB)", async () => {
    tell();
    try {
      showSetup(await ask("/voice/setup", {}));
    } catch (error) {
      tell(error);
    }
  }, "main");
  const setup = hidden(element("div"), element("p", "", "Copying a voice needs an extra download, once. Everything then happens on this computer."), download);
  setup.classList.add("steps");

  // Record or choose a file
  let recorder;
  let asked = 0; // so that a microphone that answers too late isn't used
  const record = button("Record", () => (recorder ? recorder.stop() : startRecording()));
  const picker = element("input");
  picker.type = "file";
  picker.accept = "audio/*,.aifc,.m4a,.caf";
  picker.hidden = true;
  picker.setAttribute("aria-label", "Recording");
  picker.onchange = () => {
    if (picker.files[0]) check(picker.files[0]);
    picker.value = "";
  };
  const choose = button("Choose a file", () => picker.click());
  const elsewhere = button("Record in your browser", async () => {
    tell();
    try {
      await ask("/voice/open", {});
      say("Carry on in the page that opened in your browser. The voice shows up here too when it's added.");
    } catch (error) {
      tell(error);
    }
  }, "main");
  elsewhere.hidden = true;
  const ways = element("div", "ways");
  ways.append(record, elsewhere, choose, picker);
  const blocked = hidden(element("p", "note", "The microphone is blocked here, so recording needs your usual browser. If this is your usual browser, allow the microphone for this page and load it again."));
  const meter = element("meter");
  meter.max = 1;
  meter.setAttribute("aria-label", "How loud you are");
  const live = hidden(element("div", "live"), element("strong", "", "Recording. Read the text above, then press Stop."), meter);
  const showBlocked = (isBlocked) => {
    blocked.hidden = elsewhere.hidden = !isBlocked;
    record.hidden = isBlocked;
  };
  const give = hidden(element("div"),
    element("p", "", "Give it 15 to 30 seconds of one person talking, in a quiet room and close to the microphone. The voice copies the tone too, so talk the way your videos should sound. You can read this:"),
    element("blockquote", "", TO_READ), blocked, live, ways);
  give.classList.add("steps");

  // Check it and give it a name
  const player = element("audio");
  player.controls = true;
  player.setAttribute("aria-label", "Your recording");
  const notes = element("ul", "note");
  const words = element("textarea");
  const name = element("input");
  name.type = "text";
  name.maxLength = 40;
  const permission = element("input");
  permission.type = "checkbox";
  const agree = element("label", "check");
  agree.append(permission, "This is my voice, or the person said yes to copying it");
  const add = button("Add the voice", addVoice, "main");
  const allow = () => (add.disabled = !permission.checked || !name.value.trim() || !words.value.trim());
  permission.onchange = name.oninput = words.oninput = allow;
  const wordsField = field("What it says. Correct anything that's wrong, since it helps to copy the voice", words);
  wordsField.classList.add("wide");
  const details = hidden(element("div"), player, notes, wordsField, field("Name", name), agree, add);
  details.classList.add("steps");

  const done = hidden(element("div", "steps"));
  root.append(element("h2", "", "Add a voice"), setup, give, status, problem, details, done);

  async function startRecording() {
    tell();
    const mine = ++asked;
    record.disabled = true;
    done.hidden = details.hidden = true;
    say("Waiting for the microphone. Allow it if you're asked. If nothing happens, record with another app and choose the file.");
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: true } });
    } catch {
      if (mine !== asked) return;
      say();
      record.disabled = false;
      return showBlocked(true);
    }
    if (mine !== asked) return stream.getTracks().forEach((track) => track.stop());
    say();
    record.disabled = false;
    const parts = [];
    const sound = new AudioContext();
    const analyser = sound.createAnalyser();
    sound.createMediaStreamSource(stream).connect(analyser);
    const wave = new Float32Array(analyser.fftSize);
    const began = Date.now();
    recorder = new MediaRecorder(stream, { audioBitsPerSecond: 256000 });
    recorder.ondataavailable = ({ data }) => parts.push(data);
    const count = () => {
      analyser.getFloatTimeDomainData(wave);
      meter.value = Math.min(1, Math.sqrt(wave.reduce((sum, v) => sum + v * v, 0) / wave.length) * 8);
      const seconds = Math.floor((Date.now() - began) / 1000);
      record.textContent = `Stop (${seconds} s)`;
      if (seconds >= LONGEST && recorder.state === "recording") recorder.stop();
    };
    const timer = setInterval(count, 100);
    recorder.onstop = () => {
      clearInterval(timer);
      stream.getTracks().forEach((track) => track.stop());
      sound.close();
      live.hidden = true;
      const { mimeType } = recorder;
      recorder = null;
      record.textContent = "Record again";
      record.classList.remove("recording");
      choose.disabled = false;
      check(new Blob(parts, { type: mimeType }));
    };
    recorder.start();
    record.classList.add("recording");
    choose.disabled = true;
    live.hidden = false;
    count();
  }

  async function check(file) {
    asked += 1;
    tell();
    done.hidden = details.hidden = true;
    record.disabled = choose.disabled = true;
    say("Listening to the recording…");
    try {
      const found = await ask("/voice/recording", file);
      URL.revokeObjectURL(player.src);
      player.src = URL.createObjectURL(file);
      notes.replaceChildren(...found.notes.map((note) => element("li", "", note)));
      notes.hidden = !found.notes.length;
      words.value = found.words;
      permission.checked = false;
      details.hidden = false;
      allow();
    } catch (error) {
      tell(error);
    } finally {
      say();
      record.disabled = choose.disabled = false;
    }
  }

  async function addVoice() {
    tell();
    add.disabled = true;
    try {
      const answer = await ask("/voice/add", { name: name.value, words: words.value, permission: permission.checked });
      await page.added(answer);
      details.hidden = true;
      player.pause();
      name.value = "";
      const use = button("Use it in this video", () => {
        done.hidden = true;
        page.use(answer.added);
      }, "main");
      done.replaceChildren(element("p", "", `"${title(answer.added)}" is now in the Voice menu, for this and your other videos.`), use);
      done.hidden = false;
    } catch (error) {
      tell(error);
      allow();
    }
  }

  function showSetup({ possible, ready, setup: { running, step, error } }) {
    give.hidden = !possible || !ready;
    setup.hidden = !possible || ready;
    download.hidden = running;
    if (!possible) return say("Copying a voice needs a Mac with Apple Silicon.");
    say(running ? `${step}… This can take a while. You can keep using the preview.` : "");
    if (error) tell(error);
    if (running) {
      setTimeout(() => ask("/voice").then(showSetup).catch(tell), 1000);
    }
  }

  opener.onclick = async () => {
    root.hidden = !root.hidden;
    opener.setAttribute("aria-expanded", String(!root.hidden));
    if (root.hidden) {
      asked += 1;
      record.disabled = false;
      return recorder?.stop();
    }
    tell();
    try {
      showSetup(await ask("/voice"));
      const allowed = await navigator.permissions?.query({ name: "microphone" }).catch(() => null);
      showBlocked(!navigator.mediaDevices || allowed?.state === "denied");
      root.scrollIntoView({ block: "nearest", behavior: "smooth" });
    } catch (error) {
      tell(error);
    }
  };
  if (location.hash === "#add-voice") opener.click();
}
