import { addHeading, itemTimes } from "../parts.js";

// The main points again, one by one, and what to do next.
export function summary(scene, { heading, items, next }) {
  addHeading(scene, heading);
  const times = itemTimes(scene, items.length, scene.start + 0.6, 0.6);
  const list = scene.add(scene.el, "div", "points");
  items.forEach((item, i) => {
    const point = scene.add(list, "div", "point");
    scene.tween(scene.add(point, "i", "", i + 1), times[i], 0.5, { opacity: [0, 1], scale: [0.5, 1] });
    scene.tween(scene.add(point, "strong", "", item.text), times[i] + 0.1, 0.6, { opacity: [0, 1], x: [40, 0] });
    if (item.note) scene.tween(scene.add(point, "span", "", item.note), times[i] + 0.3, 0.6, { opacity: [0, 1] });
  });
  if (next) {
    const chip = scene.add(scene.el, "div", "chip", next);
    scene.tween(chip, scene.cue("next", times.at(-1) + 1), 0.5, { opacity: [0, 1], scale: [0.7, 1] });
  }
}
