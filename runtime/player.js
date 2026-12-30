// The timeline engine. seek(t) puts every animation exactly where it belongs at
// time t, so the live preview and the frame-by-frame recorder show the same thing.

import { components } from "./components.js";
import { createCaptions } from "./captions.js";
import { addEffects } from "./effects.js";
import { drawMove, planMove, undoMove } from "./move.js";
import { element, overshoot, progress } from "./parts.js";
import { LENGTHS, clear, draw } from "./transitions.js";

let bounce = 0; // set by the theme and the motion

// How lively a video is: how far and how long things travel as they arrive, how much they
// overshoot (null for what the theme says), and how strong some effects are.
const MOTION = {
  calm: { distance: 0.4, length: 1.3, bounce: 0, pop: 0, size: 0.6, confetti: 60 },
  normal: { distance: 1, length: 1, bounce: null, pop: 2, size: 1, confetti: 130 },
  lively: { distance: 1.4, length: 0.9, bounce: 1.6, pop: 3, size: 1.3, confetti: 200 },
};

// Clips are drawn onto a canvas, which always shows the frame we asked for.
class Clip {
  constructor(info, start) {
    this.info = info;
    this.start = start;
    this.el = element("canvas");
    this.el.width = info.width;
    this.el.height = info.height;
    this.copies = [];
    this.video = element("video");
    this.video.muted = true;
    this.video.playsInline = true;
    this.video.preload = "auto";
  }

  async load() {
    const blob = await (await fetch(this.info.src)).blob();
    await new Promise((resolve, reject) => {
      this.video.onloadeddata = resolve;
      this.video.onerror = () => reject(new Error(`Can't play ${this.info.src}`));
      this.video.src = URL.createObjectURL(blob);
    });
    this.draw();
  }

  draw() {
    for (const canvas of [this.el, ...this.copies]) {
      canvas.getContext("2d").drawImage(this.video, 0, 0, canvas.width, canvas.height);
    }
  }

  // Another canvas that always shows the same frame
  copy() {
    const canvas = this.el.cloneNode();
    this.copies.push(canvas);
    this.draw();
    return canvas;
  }

  // The middle of a frame, so rounding can't land on its neighbor.
  frameTime(t) {
    const { fps, duration } = this.info;
    const last = Math.max(0, Math.round(duration * fps) - 1);
    const frame = Math.min(last, Math.max(0, Math.floor((t - this.start) * fps + 1e-6)));
    return (frame + 0.5) / fps;
  }

  async show(t) {
    const target = this.frameTime(t);
    this.video.pause();
    this.wanted = target;
    if (Math.abs(this.video.currentTime - target) > 1e-3) {
      await new Promise((resolve) => {
        this.video.addEventListener("seeked", resolve, { once: true });
        this.video.currentTime = target;
      });
    }
    if (this.wanted === target) this.draw();
  }

  // During live playback the clip runs by itself and is only nudged if it drifts.
  play(t) {
    const target = this.frameTime(t);
    const local = t - this.start;
    if (local < 0 || local >= this.info.duration) return void this.show(t);
    this.wanted = null;
    if (Math.abs(this.video.currentTime - target) > 0.15) this.video.currentTime = target;
    if (this.video.paused) this.video.play().catch(() => {});
    this.draw();
  }
}

class Scene {
  constructor(data, { name, room: [width, height], ...size }, motion) {
    this.data = data;
    this.shape = name;
    this.room = { width, height }; // the space above the captions
    this.size = { width: size.width, height: size.height };
    this.motion = motion;
    this.narrow = width < 1200; // true for vertical and square videos
    this.tweens = [];
    this.frames = [];
    this.clips = [];
    this.loading = [];
    this.arrived = new Set(); // what a "move" brings in, so it doesn't appear a second time
    this.transition = data.transition;
    this.el = element("section", `scene scene-${data.component}`);
    this.el.dataset.scene = data.id; // lets a video's style.css pick out one scene
    this.guard(() => (data.draw ?? components[data.component])(this, data.props));
  }

  // Say where a mistake is when it's in a scene written for this video.
  guard(run) {
    try {
      return run();
    } catch (error) {
      if (!this.data.draw) throw error;
      const line = error.stack?.match(/\/project\/(scenes\/[^\s:]+):(\d+)/);
      const place = line ? `${line[1]}, line ${line[2]}` : this.data.props.src.replace("/project/", "");
      throw new Error(`${place}: ${error.message}`);
    }
  }

  get start() {
    return this.data.start;
  }

  get end() {
    return this.data.end;
  }

  // When a cue fires, or the fallback if no sentence uses it.
  cue(name, fallback) {
    return this.data.sentences.find((s) => s.cue === name)?.cueTime ?? fallback;
  }

  add(parent, tag, className, text) {
    const el = element(tag, className, text);
    parent.append(el);
    return el;
  }

  // Animate opacity, x, y or scale, each given as [from, to].
  tween(el, start, length, values, ease) {
    if (!ease) {
      // Something arriving, so how lively the video is decides how.
      length *= this.motion.length;
      const shorter = ([name, [from, to]]) => [name, name === "opacity" ? [from, to] : [to + (from - to) * this.motion.distance, to]];
      if (this.motion.distance !== 1) values = Object.fromEntries(Object.entries(values).map(shorter));
    }
    this.tweens.push({ el, start, length, values, ease });
  }

  onFrame(draw) {
    this.frames.push(draw);
  }

  // A framed screenshot or clip that fits inside the given size.
  media(parent, info, maxWidth, maxHeight) {
    const fit = Math.min(maxWidth / info.width, maxHeight / info.height);
    const frame = this.add(parent, "div", "frame");
    frame.style.width = `${Math.round(info.width * fit)}px`;
    frame.style.height = `${Math.round(info.height * fit)}px`;
    let picture;
    if (info.kind === "video") {
      const clip = new Clip(info, this.start);
      this.clips.push(clip);
      this.loading.push(clip.load());
      picture = clip.el;
    } else {
      picture = element("img");
      picture.src = info.src;
      this.loading.push(picture.decode());
    }
    if (info.kind === "image") frame.dataset.src = info.src;
    frame.append(picture);
    return { frame, picture };
  }

  update(t) {
    const states = new Map();
    // A scene that slides or zooms in brings its first things along, instead of fading them in.
    const brings = !["fade", "move"].includes(this.transition);
    for (const { el, start, length, values, ease } of this.tweens) {
      const here = "opacity" in values && (this.arrived.has(el) || (brings && start < this.start + 0.2));
      const state = states.get(el) ?? {};
      states.set(el, state);
      const p = here ? 1 : progress(t, start, length, ease);
      const moved = here || ease || !bounce ? p : overshoot(progress(t, start, length, "linear"), bounce);
      for (const [name, [from, to]] of Object.entries(values)) {
        const by = name === "opacity" ? p : moved;
        if (here || t >= start || !(name in state)) state[name] = from + (to - from) * by;
      }
    }
    for (const [el, { opacity, x = 0, y = 0, scale = 1 }] of states) {
      if (opacity !== undefined) el.style.opacity = opacity;
      el.style.transform = `translate(${x}px, ${y}px) scale(${scale})`;
    }
    this.guard(() => this.frames.forEach((draw) => draw(t)));
  }
}

// Get the function that draws a scene written for this video.
async function loadCustom({ src }) {
  const file = src.replace("/project/", "");
  let module;
  try {
    module = await import(src);
  } catch (error) {
    throw new Error(`${file} can't be loaded: ${error.message}`);
  }
  if (typeof module.default !== "function") throw new Error(`${file} needs an "export default function"`);
  return module.default;
}

// Make a scene that's too tall for its space a little smaller, until it fits.
function shrinkToFit(el, room, scale) {
  el.classList.add("measuring");
  for (let zoom = 1; zoom > 0.5; zoom -= 0.03) {
    el.style.zoom = zoom;
    el.style.setProperty("--zoom", zoom);
    const boxes = [...el.children].filter((child) => !child.matches(".fx-confetti")).map((child) => child.getBoundingClientRect());
    const height = Math.max(...boxes.map((b) => b.bottom)) - Math.min(...boxes.map((b) => b.top));
    if (height / scale <= room.height + 1) break;
  }
  el.classList.remove("measuring");
}

// The user's logo, small, until a closing scene shows it large.
function createCorner({ src, width, height, ring, place }, scenes) {
  const el = element("div", `corner ${place}`);
  const img = element("img", ring ? "logo ring" : "logo");
  const fit = Math.min(72 / height, 200 / width);
  img.src = src;
  img.style.width = `${Math.round(width * fit)}px`;
  img.style.height = `${Math.round(height * fit)}px`;
  el.append(img);
  const closings = scenes.filter((scene) => scene.data.component === "closing");
  return {
    el,
    loading: img.decode(),
    update(t) {
      const near = closings.map(({ start, end }) => (t < start ? 1 : t < end ? 1 - progress(t, start, 0.4) : progress(t, end, 0.4)));
      el.style.opacity = Math.min(progress(t, 0.2, 0.6), ...near);
    },
  };
}

// With only, the id of a scene, that scene is shown without the ones before and after it.
export async function createPlayer(stage, timeline, shape, only = null) {
  const custom = timeline.scenes.filter((data) => data.component === "custom");
  await Promise.all(custom.map(async (data) => (data.draw = await loadCustom(data.props))));
  const holder = element("div", "scenes");
  const motion = MOTION[timeline.motion] ?? MOTION.normal;
  const scenes = timeline.scenes.map((data) => new Scene(data, shape, motion));
  holder.append(...scenes.map((scene) => scene.el));
  scenes[0].transition = "fade"; // there's nothing before it
  const captions = createCaptions(timeline);
  const edge = element("div", "wipe-edge");
  const corner = timeline.corner && createCorner(timeline.corner, scenes);
  stage.replaceChildren(element("div", "backdrop"), holder, edge, ...(corner ? [corner.el] : []), captions.el);
  const moves = new Map(); // for each scene that comes in with a "move", what moves
  const notes = []; // things worth telling whoever wrote the storyboard
  await Promise.all([document.fonts.ready, corner?.loading, ...scenes.flatMap((scene) => scene.loading)]);
  scenes.forEach(addEffects);

  let now = 0;

  // Resolves once every clip shows the right frame.
  async function seek(t, { playing = false } = {}) {
    now = t;
    const waiting = [];
    undoMove();
    edge.style.display = "none";
    scenes.forEach((scene, i) => {
      const next = scenes[i + 1];
      const visible = only ? scene.data.id === only : t >= scene.start && (!next || t < next.start + LENGTHS[next.transition]);
      scene.el.style.display = visible ? "" : "none";
      if (!visible) {
        for (const clip of scene.clips) clip.video.pause();
        return;
      }
      clear(scene.el);
      scene.update(t);
      for (const clip of scene.clips) {
        if (playing) clip.play(t);
        else waiting.push(clip.show(t));
      }
    });
    const i = scenes.findLastIndex((scene) => t >= scene.start);
    const { el, start, transition } = scenes[i];
    if (!only && i && t < start + LENGTHS[transition]) {
      const p = (t - start) / LENGTHS[transition];
      if (moves.has(scenes[i])) drawMove(moves.get(scenes[i]), p);
      else draw(transition, p, scenes[i - 1].el, el, edge);
    }
    captions.update(t);
    corner?.update(t);
    await Promise.all(waiting);
  }

  // Read the theme's bounce, and tell the styles how wide each title's text really is,
  // since a wrapped line leaves its box wider than the words.
  function measure() {
    const usual = Number(getComputedStyle(document.documentElement).getPropertyValue("--bounce")) || 0;
    bounce = motion.bounce ?? usual;
    const { left, top, width } = stage.getBoundingClientRect();
    const scale = width / stage.offsetWidth;
    undoMove();
    for (const scene of scenes) clear(scene.el);
    for (const scene of scenes) {
      const { el, data, room } = scene;
      const { display } = el.style;
      el.style.display = "";
      scene.update(scene.end); // numbers have no text, so no height, until they're drawn
      if (!data.draw) shrinkToFit(el, room, scale);
      for (const heading of el.querySelectorAll("h1")) {
        const range = document.createRange();
        range.selectNodeContents(heading);
        const width = range.getBoundingClientRect().width / scale / (el.style.zoom || 1);
        heading.parentElement.style.setProperty("--text-width", `${Math.round(width)}px`);
      }
      el.style.display = display;
    }
    scenes.forEach((scene, i) => {
      if (scene.data.transition !== "move" || !i) return;
      const pair = [scenes[i - 1], scene];
      const shown = pair.map(({ el }) => el.style.display);
      for (const { el } of pair) el.style.display = "";
      const move = planMove(...pair, scene.start, LENGTHS.move, { left, top, scale });
      pair.forEach(({ el }, n) => (el.style.display = shown[n]));
      if (move) moves.set(scene, move);
      else if (scene.transition === "move") {
        scene.transition = "fade";
        notes.push(`Scene '${scene.data.id}' shares nothing that can move with the scene before it, so it fades in instead.`);
      }
    });
  }

  // Measuring draws other moments, so go back to the one that was showing.
  async function refresh() {
    measure();
    await seek(now);
  }

  await refresh();
  return { timeline, duration: timeline.duration, seek, captions, refresh, notes };
}
