import { addHeading, formatter, itemTimes, progress } from "../parts.js";

// One color, because the bars are the same kind of thing. Highlighting some of
// them turns the others gray.
export function bars(scene, props) {
  addHeading(scene, props.heading);
  const { items } = props;
  const largest = props.max ?? Math.max(...items.map((item) => item.value));
  const format = formatter(props, items.map((item) => item.value));
  const highlighting = items.some((item) => item.highlight);
  const times = itemTimes(scene, items.length, scene.cue("draw", scene.start + 0.5), 0.15);
  const grid = scene.add(scene.el, "div", "bars");
  items.forEach((item, i) => {
    const label = scene.add(grid, "span", "bar-label", item.label);
    scene.tween(label, times[i], 0.5, { opacity: [0, 1] });
    const row = scene.add(grid, "div", "bar-row");
    row.style.setProperty("--share", largest ? item.value / largest : 0);
    const bar = scene.add(row, "div", "bar");
    bar.classList.toggle("quiet", highlighting && !item.highlight);
    const value = scene.add(row, "strong");
    scene.tween(value, times[i], 0.5, { opacity: [0, 1] });
    scene.onFrame((t) => {
      const p = progress(t, times[i], 1.1);
      row.style.setProperty("--progress", p);
      value.textContent = format(item.value * p);
    });
  });
}
