import { element, progress } from "../parts.js";

const headingSize = (text, large) =>
  `${Math.round(large * (text.length <= 24 ? 1 : text.length <= 48 ? 0.8 : 0.62))}px`;

export function title(scene, { heading, subheading, media }) {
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
