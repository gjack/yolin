// The "move" transition: whatever two scenes have in common glides from its place in the
// first to its place in the second, and the rest fades. Things match when they're the same
// words, picture, diagram box or line of code, or when a custom scene gives both the same
// data-move name.

import { progress } from "./parts.js";

const mix = (a, b, p) => a + (b - a) * p;

// Everything in a scene that could move, by what it is. Anything there twice is left out.
function find(root) {
  const found = new Map();
  const twice = new Set();
  const add = (kind, name, el) => {
    const key = `${kind}:${name}`;
    if (found.has(key)) twice.add(key);
    else found.set(key, { kind, el });
  };
  const look = (parent) => {
    for (const el of parent.children) {
      const words = el.textContent.trim().replace(/\s+/g, " ");
      if (el.dataset.move) add("name", el.dataset.move, el);
      else if (el.matches(".frame[data-src]")) add("frame", el.dataset.src, el);
      else if (el.matches(".box[data-box]")) add("box", el.dataset.box, el);
      else if (el.matches(".code-line-number")) add("text", `line ${words}`, el);
      else if (el.matches(".code-content")) words.length > 1 && add("code", words, el);
      else if (el.matches("h1, h2") || (el instanceof HTMLElement && !el.children.length)) {
        if (/\p{L}{2}/u.test(words)) add("text", words, el);
      } else look(el);
    }
  };
  look(root);
  for (const key of twice) found.delete(key);
  return found;
}

// The words themselves, without any indentation. The element's box can be wider.
function wordsIn(el) {
  const range = document.createRange();
  range.selectNodeContents(el);
  const texts = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    const start = texts.currentNode.data.search(/\S/);
    if (start >= 0) {
      range.setStart(texts.currentNode, start);
      break;
    }
  }
  return range;
}

// Where something is on the stage, and how many of the stage's pixels one of its own takes.
function place(kind, el, stage) {
  const box = el.getBoundingClientRect();
  let rect = box;
  if (kind === "text" || kind === "code") {
    rect = wordsIn(el).getBoundingClientRect();
  }
  const zoom = el.currentCSSZoom ?? 1;
  const unit = stage.scale * zoom;
  const style = getComputedStyle(el);
  return {
    unit,
    x: (rect.left + rect.width / 2 - stage.left) / stage.scale,
    y: (rect.top + rect.height / 2 - stage.top) / stage.scale,
    width: rect.width / stage.scale,
    height: rect.height / stage.scale,
    zoom,
    // The middle of the words, measured from the element's own corner
    origin: `${(rect.left + rect.width / 2 - box.left) / unit}px ${(rect.top + rect.height / 2 - box.top) / unit}px`,
    font: parseFloat(style.fontSize) * zoom,
    color: style.backgroundClip === "text" ? null : style.color,
  };
}

// The part of a picture that its frame shows, since it may be zoomed in.
function view(frame) {
  const outer = frame.getBoundingClientRect();
  const inner = frame.firstElementChild.getBoundingClientRect();
  return { scale: inner.width / outer.width, x: (inner.left - outer.left) / outer.width, y: (inner.top - outer.top) / outer.height };
}

// Work out what moves from where to where. Returns null if the scenes share nothing.
export function planMove(before, after, start, length, stage) {
  after.arrived = new Set();
  before.update(start);
  after.update(start + length);
  const old = find(before.el);
  const pairs = [];
  for (const [key, { kind, el: b }] of find(after.el)) {
    const a = old.get(key)?.el;
    if (!a?.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    const [from, to] = [place(kind, a, stage), place(kind, b, stage)];
    const words = kind === "text" || kind === "code";
    const size = words ? from.font / to.font : from.width / to.width;
    // Words that wrap differently can't turn into each other, so they fade like the rest.
    if (words && Math.abs(from.width / (to.width * size) - 1) > 0.08) continue;
    pairs.push({ kind, a, b, from, size, view: kind === "frame" && view(a) });
    for (let part = b; part !== after.el; part = part.parentElement) after.arrived.add(part);
  }
  if (!pairs.length) return null;
  after.update(start + length); // now that everything that moves is in its final place
  for (const pair of pairs) {
    pair.to = place(pair.kind, pair.b, stage);
    if (pair.kind === "frame" || pair.kind === "name") pair.size = pair.from.width / pair.to.width;
  }
  const panels = [before, after].map((scene) => scene.el.querySelector(".code-panel"));
  const panel = panels.every(Boolean) && {
    el: panels[1], from: place("panel", panels[0], stage), to: place("panel", panels[1], stage),
  };
  return { before, after, pairs, panel };
}

let changed = []; // styles to put back before drawing another moment

function set(el, name, value) {
  changed.push([el, name, el.style[name]]);
  el.style[name] = value;
}

export function undoMove() {
  for (const [el, name, value] of changed.reverse()) el.style[name] = value;
  changed = [];
}

function fade(el, amount) {
  set(el, "opacity", parseFloat(getComputedStyle(el).opacity) * amount);
}

// Fade the largest parts that hold nothing that moves.
function fadeRest(parent, moving, amount, holders = () => {}) {
  for (const el of parent.children) {
    if (moving.includes(el)) continue;
    if (moving.some((m) => el.contains(m))) {
      holders(el);
      fadeRest(el, moving, amount);
    } else fade(el, typeof amount === "function" ? amount(el) : amount);
  }
}

export function drawMove({ before, after, pairs, panel }, time) {
  const p = progress(time, 0, 1, "inOut");
  fadeRest(before.el, pairs.map(({ a }) => a), 1 - progress(time, 0, 0.45),
    (el) => fade(el, 1 - progress(time, 0.5, 0.5)));
  // New lines of code wait until the others have made room for them.
  const arriving = (el) => (el.closest(".code-panel") ? progress(time, 0.65, 0.35) : progress(time, 0.35, 0.65));
  fadeRest(after.el, pairs.map(({ b }) => b), arriving);

  for (const { kind, a, b, from, to, size, view: part } of pairs) {
    const x = ((from.x - to.x) * (1 - p)) / to.zoom;
    const y = ((from.y - to.y) * (1 - p)) / to.zoom;
    if (kind === "box") {
      // Its size changes instead of its scale, which keeps the words in shape.
      const width = mix(from.width, to.width, p) / to.zoom;
      const height = mix(from.height, to.height, p) / to.zoom;
      const [dx, dy] = [to.width / to.zoom - width, to.height / to.zoom - height];
      set(b, "transform", `translate(${x + dx / 2}px, ${y + dy / 2}px)`);
      set(b, "width", `${width}px`);
      set(b, "height", `${height}px`);
    } else {
      set(b, "transform", `translate(${x}px, ${y}px) scale(${mix(size, 1, p)}) ${b.style.transform}`);
      set(b, "transformOrigin", to.origin);
      if (from.color && to.color) set(b, "color", `color-mix(in srgb, ${to.color} ${100 * p}%, ${from.color})`);
    }
    if (part) {
      const picture = b.firstElementChild;
      const [ox, oy] = getComputedStyle(picture).transformOrigin.split(" ").map(parseFloat);
      const scale = mix(part.scale, 1, p);
      const shift = (at, origin, length) => mix(at, 0, p) * length - origin * (1 - scale);
      set(picture, "transform", `translate(${shift(part.x, ox, picture.offsetWidth)}px, ${shift(part.y, oy, picture.offsetHeight)}px) scale(${scale}) ${picture.style.transform}`);
    }
    set(a, "visibility", "hidden");
  }
  if (panel) {
    // Show as much of the new panel as the old one covered, then open or close it.
    const { el, from, to } = panel;
    const shadow = 150 * progress(p, 0.9, 0.1, "linear");
    const side = (gap) => `${(gap * (1 - p)) / to.zoom - shadow}px`;
    const [x, y] = [(to.width - from.width) / 2, (to.height - from.height) / 2];
    const [dx, dy] = [from.x - to.x, from.y - to.y];
    set(el, "clipPath", `inset(${side(y + dy)} ${side(x - dx)} ${side(y - dy)} ${side(x + dx)} round 22px)`);
  }
}
