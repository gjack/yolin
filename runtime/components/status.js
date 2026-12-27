import { addHeading, itemTimes } from "../parts.js";

// Each status has its own symbol and wording, so it never depends on color alone.
const STATUSES = {
  done: ["✓", "Done"],
  doing: ["●", "In progress"],
  todo: ["○", "To do"],
  blocked: ["✕", "Blocked"],
};

export function status(scene, { heading, items }) {
  addHeading(scene, heading);
  const times = itemTimes(scene, items.length, scene.start + 0.5);
  const list = scene.add(scene.el, "div", `status-list${items.length > 5 ? " compact" : ""}`);
  items.forEach((item, i) => {
    const row = scene.add(list, "div", "status-row");
    scene.tween(row, times[i], 0.5, { opacity: [0, 1], x: [-40, 0] });
    const text = scene.add(row, "div", "status-text");
    scene.add(text, "strong", "", item.text);
    if (item.note) scene.add(text, "span", "", item.note);
    const [symbol, words] = STATUSES[item.status];
    const badge = scene.add(row, "div", `badge ${item.status}`);
    scene.add(badge, "i", "", symbol);
    scene.add(badge, "span", "", words);
    scene.tween(badge, times[i] + 0.3, 0.4, { opacity: [0, 1], scale: [0.6, 1] });
  });
}
