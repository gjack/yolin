import { addHeading, formatter, itemTimes, progress } from "../parts.js";

export function progressBars(scene, props) {
  addHeading(scene, props.heading);
  const { items, max } = props;
  const format = formatter(props, items.map((item) => item.value));
  const times = itemTimes(scene, items.length, scene.cue("fill", scene.start + 0.9), 0.3);
  const list = scene.add(scene.el, "div", "progress-list");
  items.forEach((item, i) => {
    const row = scene.add(list, "div", "progress-row");
    scene.tween(row, scene.start + 0.2 + i * 0.1, 0.6, { opacity: [0, 1], y: [30, 0] });
    scene.add(row, "span", "progress-label", item.label);
    const value = scene.add(row, "strong");
    const track = scene.add(row, "div", "track");
    track.style.setProperty("--share", item.value / max);
    scene.add(track, "div", "fill");
    scene.onFrame((t) => {
      const p = progress(t, times[i], 1.3);
      track.style.setProperty("--progress", p);
      value.textContent = format(item.value * p);
    });
    if (item.note) {
      const note = scene.add(row, "span", "progress-note", item.note);
      scene.tween(note, times[i] + 1, 0.5, { opacity: [0, 1] });
    }
  });
}
