// Effects a storyboard can add to any scene: ways for something to appear, ways to draw
// attention to it, and camera moves. Each one finds what it's on, then follows from the time alone.

import { confetti } from "./confetti.js";
import { element, overshoot, progress } from "./parts.js";

const NAMED = { heading: "h1, h2", picture: ".frame", number: ".number", note: ".chip", code: ".code-panel" };
// What moves or lights up together when an effect is on some words inside it
const BLOCKS = ".box, .chip, .frame, .status-row, .check-row, .point, .code-panel, .event";
// What stays sharp together, which can be smaller or larger than that
const TOGETHER = `.code-line, .bar-row, .progress-row, .stack-row, .figure, .column, .marker, ${BLOCKS}`;
const clean = (text) => text.replace(/\s+/g, " ");

function fail(scene, { effect, on }, why) {
  throw new Error(`Scene '${scene.data.id}': the effect '${effect}' ${why.replace("%", `'${on}'`)}`);
}

// The smallest element that holds the words, or the one with that name.
function find(scene, fx) {
  if (NAMED[fx.on]) return scene.el.querySelector(NAMED[fx.on]) ?? fail(scene, fx, "can't find a % in this scene");
  for (const same of [(s) => s, (s) => s.toLowerCase()]) {
    const holds = (el) => same(clean(el.textContent)).includes(same(clean(fx.on)));
    if (!holds(scene.el)) continue;
    let el = scene.el;
    for (let next = el; next; next = [...el.children].find(holds)) el = next;
    if (el !== scene.el) return el;
  }
  return fail(scene, fx, "can't find % on screen. Use words exactly as they're shown");
}

function textNodes(el) {
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  return nodes;
}

// Put spans around some words. They can cross other elements, such as colored code, so
// there can be several spans, each with the share of the words before and after it.
function wrap(el, words) {
  const nodes = textNodes(el);
  const all = nodes.map((node) => node.data).join("");
  let from = words ? all.indexOf(words) : 0;
  if (from < 0) from = all.toLowerCase().indexOf(words.toLowerCase());
  if (from < 0) return []; // spread over lines or elements in a way that can't be marked
  const length = words ? words.length : all.length;
  const parts = [];
  let at = 0;
  for (const node of nodes) {
    const size = node.data.length;
    const [a, b] = [Math.max(from - at, 0), Math.min(from + length - at, size)];
    if (a < b) {
      const range = document.createRange();
      range.setStart(node, a);
      range.setEnd(node, b);
      const span = document.createElement("span");
      range.surroundContents(span);
      parts.push({ span, from: (at + a - from) / length, to: (at + b - from) / length });
    }
    at += size;
  }
  return parts;
}

// Take over from the way something normally appears. Returns when it would have.
function takeOver(scene, el, at) {
  const own = scene.tweens.findIndex((tween) => tween.el === el && "opacity" in tween.values);
  const start = own < 0 ? scene.start + 0.2 : scene.tweens.splice(own, 1)[0].start;
  return at ?? start;
}

function mark(kind, length) {
  return (scene, fx) => {
    const parts = wrap(find(scene, fx), NAMED[fx.on] ? null : fx.on);
    if (!parts.length) fail(scene, fx, "can't mark %, because it isn't together on screen");
    for (const { span } of parts) span.className = `fx-${kind}`;
    scene.onFrame((t) => {
      const p = progress(t, fx.at, length, "inOut");
      for (const { span, from, to } of parts) {
        span.style.setProperty("--drawn", Math.min(1, Math.max(0, (p - from) / (to - from))));
      }
    });
  };
}

function block(scene, fx) {
  const el = find(scene, fx);
  return el.closest(BLOCKS) ?? el;
}

// A blur or a glow, which can be on the same element as another one.
function setFilter(el, name, value) {
  el.filters ??= {};
  el.filters[name] = value;
  el.style.filter = Object.values(el.filters).filter(Boolean).join(" ");
}

// A layer over a picture that copies how it's zoomed, so what's on it stays on its spot.
function layerOver(scene, frame) {
  const picture = frame.firstElementChild;
  const layer = element("div", "fx-layer");
  frame.append(layer);
  scene.onFrame(() => {
    layer.style.transform = picture.style.transform;
    layer.style.transformOrigin = picture.style.transformOrigin;
  });
  return layer;
}

const smooth = (p) => (1 - Math.cos(Math.PI * p)) / 2;

// How far along a camera move is. Without words to start with, it goes on for the whole
// scene, and a little longer so that it doesn't stop while the next one comes in.
function along(scene, fx, t) {
  const start = fx.at ?? scene.start;
  const end = fx.until ?? scene.end + 1;
  const p = progress(t, start, end - start, "linear");
  return fx.at == null ? p : smooth(p);
}

const CAMERA = {
  // Slowly closer to a spot
  drift(scene, fx) {
    const { style } = find(scene, fx).firstElementChild;
    style.transformOrigin = `${(fx.x ?? 0.5) * 100}% ${(fx.y ?? 0.5) * 100}%`;
    scene.onFrame((t) => (style.transform = `scale(${1 + (fx.scale - 1) * along(scene, fx, t)})`));
  },

  // Across a picture that's larger than its frame, without ever showing past its edges
  pan(scene, fx) {
    const { style } = find(scene, fx).firstElementChild;
    style.transformOrigin = "50% 50%";
    const furthest = (fx.scale - 1) / 2;
    const shift = (at) => Math.max(-furthest, Math.min(furthest, (0.5 - at) * fx.scale)) * 100;
    scene.onFrame((t) => {
      const p = along(scene, fx, t);
      const [x, y] = [[fx.x, fx.to_x], [fx.y, fx.to_y]].map(([from, to]) => shift(from) + (shift(to) - shift(from)) * p);
      style.transform = `translate(${x}%, ${y}%) scale(${fx.scale})`;
    });
  },

  // Turned a little to one side, and slowly back
  tilt(scene, fx) {
    const el = block(scene, fx);
    el.parentElement.style.perspective = "1800px";
    const most = 14 * scene.motion.size;
    scene.onFrame((t) => {
      const p = fx.at == null ? 1 : progress(t, fx.at, 1, "inOut");
      const back = progress(t, fx.at ?? scene.start, scene.end + 1 - (fx.at ?? scene.start), "linear");
      el.style.rotate = `-0.3 1 0 ${-most * p * (1 - 0.6 * back)}deg`;
    });
  },
};

const ATTENTION = {
  // Everything else goes out of focus
  focus(scene, fx) {
    const amount = (t) => progress(t, fx.at, 0.6, "inOut") * (1 - progress(t, fx.until ?? Infinity, 0.6, "inOut"));
    let el = find(scene, fx);
    const keep = [];
    if (fx.x != null) {
      const picture = el.firstElementChild;
      const copy = scene.clips.find((clip) => clip.el === picture)?.copy() ?? picture.cloneNode();
      copy.removeAttribute("style"); // the layer follows the zoom for it
      const veil = element("div", "fx-veil");
      veil.append(copy);
      veil.style.setProperty("--x", `${fx.x * 100}%`);
      veil.style.setProperty("--y", `${fx.y * 100}%`);
      veil.style.setProperty("--spot", `${(fx.size / 2) * parseFloat(el.style.width)}px`);
      layerOver(scene, el).append(veil);
      scene.onFrame((t) => (veil.style.opacity = amount(t)));
    } else {
      el = el.closest(TOGETHER) ?? el;
      if (el.matches(".bar-label")) keep.push(el.nextElementSibling);
      if (el.matches(".bar-row, .stack-row")) keep.push(el.previousElementSibling);
    }
    const others = [];
    for (let part = el; part !== scene.el; part = part.parentElement) {
      others.push(...[...part.parentElement.children].filter((other) => other !== part && !keep.includes(other)));
    }
    scene.onFrame((t) => {
      const p = amount(t);
      for (const other of others) setFilter(other, "focus", p && `blur(${7 * p}px) opacity(${1 - 0.5 * p})`);
    });
  },

  highlight: mark("highlight", 0.7),
  underline: mark("underline", 0.6),

  ring(scene, fx) {
    const ring = document.createElement("div");
    ring.className = "fx-ring";
    const until = fx.until ?? Infinity;
    scene.onFrame((t) => {
      ring.style.opacity = progress(t, fx.at, 0.25) * (1 - progress(t, until, 0.3));
      ring.style.scale = 1 + 0.6 * (1 - overshoot(progress(t, fx.at, 0.6, "linear"), 1.2));
    });
    if (fx.on !== "picture") {
      const parts = wrap(find(scene, fx), NAMED[fx.on] ? null : fx.on);
      if (parts.length !== 1) fail(scene, fx, "can't go around %, because it isn't together on screen");
      parts[0].span.className = "fx-ringed";
      parts[0].span.append(ring);
      return;
    }
    ring.style.cssText = `left: ${fx.x * 100}%; top: ${fx.y * 100}%; width: ${fx.size * 100}%`;
    ring.classList.add("round");
    layerOver(scene, find(scene, fx)).append(ring);
  },

  // Two soft pulses
  glow(scene, fx) {
    const el = block(scene, fx);
    scene.onFrame((t) => {
      const p = (t - fx.at) / 2.4;
      const light = p > 0 && p < 1 ? Math.sin(p * 2 * Math.PI) ** 2 : 0;
      setFilter(el, "glow", light && `drop-shadow(0 0 ${36 * light}px color-mix(in srgb, var(--accent) ${90 * light}%, transparent))`);
    });
  },

  // A light that sweeps across once
  shine(scene, fx) {
    const el = block(scene, fx);
    const light = document.createElement("div");
    light.className = "fx-shine";
    if (getComputedStyle(el).position === "static") el.style.position = "relative";
    el.append(light);
    scene.onFrame((t) => {
      const p = progress(t, fx.at, 1.1, "inOut");
      light.style.opacity = p > 0 && p < 1 ? 1 : 0;
      light.style.backgroundPosition = `${120 - 140 * p}% 0`;
    });
  },

  shake(scene, fx) {
    const el = block(scene, fx);
    scene.onFrame((t) => {
      const p = (t - fx.at) / 0.6;
      el.style.translate = p > 0 && p < 1 ? `${16 * scene.motion.size * (1 - p) * Math.sin(p * 8 * Math.PI)}px 0` : "";
    });
  },
};

// Something a "move" brought in from the scene before is already there.
function appear(scene, fx, el, draw) {
  const start = takeOver(scene, el, fx.at);
  scene.onFrame((t) => draw(scene.arrived.has(el) ? Infinity : t, start));
}

const APPEARING = {
  typewriter(scene, fx) {
    const el = find(scene, fx);
    const parts = textNodes(el).map((node) => {
      const text = node.data;
      const rest = document.createElement("span"); // keeps its place, so nothing moves
      node.after(rest);
      return { node, text, rest };
    });
    const total = parts.reduce((sum, { text }) => sum + text.length, 0);
    const length = Math.min(2.5, total / 20);
    appear(scene, fx, el, (t, start) => {
      let left = Math.floor(total * progress(t, start, length, "linear"));
      const typing = t >= start - 0.3 && t < start + length + 0.6;
      let caret = typing;
      for (const [i, { node, text, rest }] of parts.entries()) {
        node.data = text.slice(0, left);
        rest.textContent = text.slice(left);
        const here = caret && (left < text.length || i === parts.length - 1);
        rest.className = here ? "fx-untyped caret" : "fx-untyped";
        if (here) caret = false;
        left = Math.max(0, left - text.length);
      }
    });
  },

  words(scene, fx) {
    const el = find(scene, fx);
    const words = [];
    for (const node of textNodes(el)) {
      const parts = node.data.split(/(\s+)/).filter(Boolean).map((part) => {
        if (/^\s/.test(part)) return part;
        const span = document.createElement("span");
        span.className = "fx-word";
        span.textContent = part;
        words.push(span);
        return span;
      });
      node.replaceWith(...parts);
    }
    const step = Math.min(0.16, 2 / words.length);
    appear(scene, fx, el, (t, start) => {
      words.forEach((word, i) => {
        const p = progress(t, start + i * step, 0.45);
        word.style.opacity = p;
        word.style.translate = `0 ${0.45 * (1 - p)}em`;
      });
    });
  },

  pop(scene, fx) {
    const el = block(scene, fx);
    appear(scene, fx, el, (t, start) => {
      el.style.opacity = progress(t, start, 0.15);
      el.style.scale = Math.max(0, overshoot(progress(t, start, 0.55, "linear"), scene.motion.pop));
    });
  },

  // In from the side, blurred while it's fast
  "slide-in"(scene, fx) {
    const el = block(scene, fx);
    appear(scene, fx, el, (t, start) => {
      const p = progress(t, start, 0.7);
      el.style.opacity = progress(t, start, 0.3);
      el.style.translate = p < 1 ? `${-500 * (1 - p)}px 0` : "";
      setFilter(el, "slide", p < 0.98 && `blur(${14 * (1 - p)}px)`);
    });
  },

  // Uncovered from left to right
  reveal(scene, fx) {
    const el = block(scene, fx);
    appear(scene, fx, el, (t, start) => {
      const p = progress(t, start, 0.9, "inOut");
      el.style.clipPath = p < 1 ? `inset(-20% ${100 * (1 - p)}% -20% -5%)` : "";
      el.style.opacity = p > 0 ? 1 : 0;
    });
  },
};

export function addEffects(scene) {
  const effects = scene.data.effects ?? [];
  // The camera first, since what's on a picture follows it.
  for (const fx of effects) CAMERA[fx.effect]?.(scene, fx);
  // Marks next: they look for whole words, and some ways to appear take words apart.
  for (const fx of effects) ATTENTION[fx.effect]?.(scene, fx);
  for (const fx of effects) APPEARING[fx.effect]?.(scene, fx);
  for (const fx of effects) if (fx.effect === "confetti") confetti(scene, fx.at, scene.motion.confetti);
}
