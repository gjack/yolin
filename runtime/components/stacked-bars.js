import { addHeading, formatter, itemTimes, progress } from "../parts.js";

export function stackedBars(scene, props) {
  addHeading(scene, props.heading);
  const { parts, rows } = props;
  const totals = rows.map((row) => row.values.reduce((sum, value) => sum + value, 0));
  const largest = Math.max(...totals);
  const room = scene.narrow ? 520 : 1080; // for the longest row
  const format = formatter(props, rows.flatMap((row) => row.values));
  const draw = scene.cue("draw", scene.start + 0.6);
  const times = itemTimes(scene, rows.length, draw, 0.25);

  const legend = scene.add(scene.el, "div", "legend");
  scene.tween(legend, scene.start + 0.3, 0.6, { opacity: [0, 1] });
  parts.forEach((name, i) => {
    const key = scene.add(legend, "span", "", name);
    key.style.setProperty("--color", `var(--chart-${i + 1})`);
  });

  const grid = scene.add(scene.el, "div", "stacks");
  rows.forEach((row, r) => {
    scene.tween(scene.add(grid, "span", "bar-label", row.label), times[r], 0.5, { opacity: [0, 1] });
    const line = scene.add(grid, "div", "stack-row");
    const stack = scene.add(line, "div", "stack");
    row.values.forEach((value, i) => {
      if (!value) return;
      const width = (value / largest) * room;
      const text = format(value);
      // A number that doesn't fit its block is left out, never cut off.
      const block = scene.add(stack, "span", "", width > text.length * 19 + 28 ? text : "");
      block.style.width = `${width}px`;
      block.style.background = `var(--chart-${i + 1})`;
      block.style.color = i ? "var(--on-chart)" : "var(--on-chart-1)";
    });
    scene.onFrame((t) => stack.style.setProperty("--progress", progress(t, times[r], 1.1)));
    scene.tween(scene.add(line, "strong", "", format(totals[r])), times[r] + 0.8, 0.5, { opacity: [0, 1] });
  });
}
