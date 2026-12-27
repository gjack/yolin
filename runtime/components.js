// The building blocks for scenes. Colors, fonts and shapes come from the theme.

import { element, progress } from "./player.js";

const headingSize = (text, large) =>
  `${Math.round(large * (text.length <= 24 ? 1 : text.length <= 48 ? 0.8 : 0.62))}px`;

function title(scene, { heading, subheading, media }) {
  const at = scene.start;
  const text = scene.add(scene.el, "div", "title-text");
  const h1 = scene.add(text, "h1");
  // Keep short hyphenated words, like "plant-watering", on one line.
  for (const part of heading.split(/(\S+-\S+)/)) {
    h1.append(/-/.test(part) && part.length <= 16 ? element("span", "together", part) : part);
  }
  h1.style.fontSize = headingSize(heading, media ? 116 : 148);
  scene.tween(h1, at + 0.15, 0.9, { opacity: [0, 1], y: [50, 0] });
  const rule = scene.add(text, "div", "rule");
  scene.onFrame((t) => rule.style.setProperty("--progress", progress(t, at + 0.5, 0.8)));
  if (subheading) {
    const p = scene.add(text, "p", "", subheading);
    scene.tween(p, scene.cue("subheading", at + 0.6), 0.8, { opacity: [0, 1], y: [30, 0] });
  }
  if (media) {
    scene.el.classList.add("with-media");
    const { frame } = scene.media(scene.el, media, 860, 700);
    scene.tween(frame, scene.cue("media", at + 0.4), 1, { opacity: [0, 1], x: [90, 0] });
  }
}

function stat(scene, props) {
  const at = scene.start;
  const count = scene.cue("count-up", at + 0.3);
  const format = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: props.decimals,
    maximumFractionDigits: props.decimals,
  });
  const number = scene.add(scene.el, "div", "number");
  scene.tween(number, at + 0.1, 0.7, { opacity: [0, 1], scale: [0.85, 1] });
  scene.onFrame((t) => {
    const value = props.from + (props.to - props.from) * progress(t, count, 1.8);
    number.textContent = `${props.prefix}${format.format(value)}${props.suffix}`;
  });
  const label = scene.add(scene.el, "p", "label", props.label);
  scene.tween(label, at + 0.4, 0.8, { opacity: [0, 1], y: [30, 0] });
  if (props.note) {
    const chip = scene.add(scene.el, "div", "chip", props.note);
    scene.tween(chip, scene.cue("note", count + 1.8), 0.5, { opacity: [0, 1], scale: [0.7, 1] });
  }
}

function media(scene, { media: info, heading, zoom }) {
  const at = scene.start;
  if (heading) {
    const h2 = scene.add(scene.el, "h2", "", heading);
    scene.tween(h2, at + 0.1, 0.7, { opacity: [0, 1], y: [30, 0] });
  }
  const { frame, picture } = scene.media(scene.el, info, 1500, heading ? 640 : 760);
  scene.tween(frame, at + 0.15, 0.9, { opacity: [0, 1], y: [60, 0] });
  const target = zoom ?? { x: 0.5, y: 0.5, scale: 1.8 };
  picture.style.transformOrigin = `${target.x * 100}% ${target.y * 100}%`;
  const zoomIn = scene.cue("zoom");
  const zoomOut = scene.cue("zoom-out");
  if (zoomIn !== undefined) {
    scene.tween(picture, zoomIn, 1.3, { scale: [1, target.scale] }, "inOut");
    if (zoomOut !== undefined)
      scene.tween(picture, zoomOut, 1.3, { scale: [target.scale, 1] }, "inOut");
  }
}

export const components = { title, stat, media };
