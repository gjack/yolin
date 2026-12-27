// How one scene turns into the next. Everything is set from p, which goes from 0 to 1.

import { progress } from "./parts.js";

// In seconds. The new scene's time starts when the transition does.
export const LENGTHS = { cut: 0, fade: 0.5, blur: 0.6, slide: 0.7, "slide-up": 0.7, wipe: 0.7, zoom: 0.7, move: 0.9 };

const ease = (p) => progress(p, 0, 1, "inOut");

const DRAW = {
  cut() {},
  fade(p, before, after) {
    before.opacity = 1 - ease(p);
    after.opacity = ease(p);
  },
  blur(p, before, after) {
    this.fade(p, before, after);
    before.filter = `blur(${30 * ease(p)}px)`;
    after.filter = `blur(${30 * (1 - ease(p))}px)`;
  },
  slide(p, before, after) {
    before.transform = `translateX(${-100 * ease(p)}%)`;
    after.transform = `translateX(${100 * (1 - ease(p))}%)`;
  },
  "slide-up"(p, before, after) {
    before.transform = `translateY(${-100 * ease(p)}%)`;
    after.transform = `translateY(${100 * (1 - ease(p))}%)`;
  },
  wipe(p, before, after, edge) {
    const at = 100 * ease(p);
    before.clipPath = `inset(0 0 0 ${at}%)`;
    after.clipPath = `inset(0 ${100 - at}% 0 0)`;
    edge.display = "";
    edge.left = `${at}%`;
  },
  // Go into the old scene and come out in the new one.
  zoom(p, before, after) {
    before.transform = `scale(${1 + 0.6 * ease(p)})`;
    before.opacity = 1 - progress(p, 0, 0.6);
    after.transform = `scale(${0.7 + 0.3 * progress(p, 0.1, 0.9)})`;
    after.opacity = progress(p, 0.25, 0.6);
  },
};

export function draw(kind, p, before, after, edge) {
  DRAW[kind](p, before.style, after.style, edge.style);
}

export function clear(el) {
  for (const name of ["opacity", "filter", "transform", "clipPath"]) el.style[name] = "";
}
