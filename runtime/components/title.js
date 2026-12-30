import { element, progress } from "../parts.js";

// Smaller for long titles, and for a long word that wouldn't fit on a line.
export function headingSize(text, large, width) {
  const longest = Math.max(...text.split(/\s+/).map((word) => word.length));
  const size = large * (text.length <= 24 ? 1 : text.length <= 48 ? 0.8 : 0.62);
  return Math.round(Math.min(size, width / (longest * 0.55)));
}

export function title(scene, { heading, subheading, media }) {
  const at = scene.start;
  const { room, narrow } = scene;
  const text = scene.add(scene.el, "div", "title-text");
  const h1 = scene.add(text, "h1");
  // Keep short hyphenated words, like "plant-watering", on one line.
  for (const part of heading.split(/(\S+-\S+)/)) {
    h1.append(/-/.test(part) && part.length <= 16 ? element("span", "together", part) : part);
  }
  const larger = scene.data.id === "thumbnail" ? 1.5 : 1; // it's shown small
  const size = headingSize(heading, larger * (media ? (narrow ? 100 : 116) : 148), media && !narrow ? room.width - 940 : room.width);
  h1.style.fontSize = `${size}px`;
  scene.tween(h1, at + 0.15, 0.9, { opacity: [0, 1], y: [50, 0] });
  const rule = scene.add(text, "div", "rule");
  scene.onFrame((t) => rule.style.setProperty("--progress", progress(t, at + 0.5, 0.8)));
  if (subheading) {
    const p = scene.add(text, "p", "", subheading);
    scene.tween(p, scene.cue("subheading", at + 0.6), 0.8, { opacity: [0, 1], y: [30, 0] });
  }
  if (media) {
    scene.el.classList.add("with-media");
    // In a narrow video the picture goes under the text, in the height that's left.
    const lines = (words, size) => Math.ceil((words.length * size * 0.6) / room.width);
    const above = lines(heading, size) * size * 1.08 + 88 + (subheading ? lines(subheading, 48) * 65 : 0) + 64;
    const { frame } = narrow
      ? scene.media(scene.el, media, room.width, Math.max(200, room.height - above))
      : scene.media(scene.el, media, 860, 700);
    scene.tween(frame, scene.cue("media", at + 0.4), 1, { opacity: [0, 1], [narrow ? "y" : "x"]: [90, 0] });
  }
}
