import { addHeading, itemTimes, progress, svg } from "../parts.js";

const MARKS = { yes: "M14 29 L24 39 L42 18", no: "M18 18 L38 38 M38 18 L18 38" };

// The whole list is there from the start, and each item is ticked at its cue.
export function checklist(scene, { heading, items }) {
  addHeading(scene, heading);
  const times = itemTimes(scene, items.length, scene.start + 1, 0.5);
  const list = scene.add(scene.el, "div", "checklist");
  items.forEach((item, i) => {
    const row = scene.add(list, "div", "check-row");
    scene.tween(row, scene.start + 0.3 + i * 0.08, 0.5, { opacity: [0, 1], y: [24, 0] });
    const icon = svg(row, "svg", { class: item.ok ? "yes" : "no", viewBox: "0 0 56 56", width: 60, height: 60 });
    svg(icon, "circle", { class: "ring", cx: 28, cy: 28, r: 26 });
    const disc = svg(icon, "circle", { class: "disc", cx: 28, cy: 28, r: 28 });
    const mark = svg(icon, "path", { d: item.ok ? MARKS.yes : MARKS.no, pathLength: 1 });
    const text = scene.add(row, "span", "", item.text);
    scene.onFrame((t) => {
      disc.style.opacity = progress(t, times[i], 0.25);
      mark.style.strokeDashoffset = 1 - progress(t, times[i] + 0.1, 0.35);
      mark.style.opacity = t < times[i] + 0.1 ? 0 : 1;
      text.style.opacity = 0.55 + 0.45 * progress(t, times[i], 0.3);
    });
  });
}
