// Small helpers shared by the player and the components.

const EASES = {
  linear: (p) => p,
  out: (p) => 1 - (1 - p) ** 3,
  inOut: (p) => (p < 0.5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2),
};

// Like "out", but goes a little too far and settles back. Used by lively themes.
export const overshoot = (p, amount) => 1 + (amount + 1) * (p - 1) ** 3 + amount * (p - 1) ** 2;

export const progress = (t, start, length, ease = "out") =>
  EASES[ease](Math.min(1, Math.max(0, (t - start) / length)));

export function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text != null) el.textContent = text;
  return el;
}

// For names in menus, such as "starry-night".
export const title = (name) => (name[0].toUpperCase() + name.slice(1)).replaceAll("-", " ");

// Ask the preview's server for something.
export async function ask(path, body) {
  const file = body instanceof Blob;
  const request = body && {
    method: "POST", headers: { "Content-Type": file ? "application/octet-stream" : "application/json" }, body: file ? body : JSON.stringify(body),
  };
  const answer = await (await fetch(path, request)).json();
  if (answer.error) throw new Error(answer.error);
  return answer;
}

export function addHeading(scene, text) {
  if (!text) return;
  const h2 = scene.add(scene.el, "h2", "", text);
  scene.tween(h2, scene.start + 0.1, 0.7, { opacity: [0, 1], y: [30, 0] });
}

// The height left for the rest of the scene under a heading, which may wrap.
export function roomBelow(scene, heading) {
  const lines = heading ? Math.ceil((heading.length * 31) / scene.room.width) : 0;
  return scene.room.height - (lines ? lines * 65 + 52 : 0);
}

// Shows numbers with the scene's prefix and suffix, and as many decimals as the
// data itself has, so that a number doesn't change width while it counts.
export function formatter({ prefix = "", suffix = "", decimals }, values) {
  const places = decimals ?? Math.max(0, ...values.map((v) => (String(v).split(".")[1] ?? "").length));
  const digits = Math.min(4, places);
  const number = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return (value) => `${value < 0 ? "−" : ""}${prefix}${number.format(Math.abs(value))}${suffix}`;
}

// When each item in a list appears: at its own cue, or shortly after the one before.
export function itemTimes(scene, count, first, step = 0.25) {
  let last = first - step;
  return Array.from({ length: count }, (_, i) => (last = scene.cue(`item-${i + 1}`, last + step)));
}

export function svg(parent, tag, attributes = {}, text) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) el.setAttribute(name, value);
  if (text != null) el.textContent = text;
  parent.append(el);
  return el;
}

// About five round numbers from min to max. With `cover`, the first and last go
// far enough to include both ends.
export function ticks(min, max, cover = false) {
  const rough = (max - min) / 5;
  const size = 10 ** Math.floor(Math.log10(rough));
  const step = size * [1, 2, 2.5, 5, 10].find((n) => size * n >= rough * 0.999);
  const first = cover ? Math.floor(min / step + 1e-9) : Math.ceil(min / step - 1e-9);
  const last = cover ? Math.ceil(max / step - 1e-9) : Math.floor(max / step + 1e-9);
  return Array.from({ length: last - first + 1 }, (_, i) => Number(((first + i) * step).toPrecision(12)));
}

// Random numbers from 0 to 1 that are the same every time, for a given seed.
export function random(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let n = Math.imul(state ^ (state >>> 15), state | 1);
    n ^= n + Math.imul(n ^ (n >>> 7), n | 61);
    return ((n ^ (n >>> 14)) >>> 0) / 2 ** 32;
  };
}
