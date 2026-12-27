import { addHeading, formatter, progress, roomBelow, svg, ticks } from "../parts.js";

const LABEL_GAP = 46; // the least space between two values at the end of the lines

export function lineChart(scene, props) {
  addHeading(scene, props.heading);
  const { labels, series } = props;
  // Leave room for the legend and the note.
  const width = Math.min(1640, scene.room.width);
  const height = Math.min(scene.narrow ? 760 : 610, roomBelow(scene, props.heading) - 83) - (series.length > 1 ? 40 : 0) - (props.note ? 60 : 0);
  const plot = { left: 130, right: width - 200, top: 24, bottom: height - 70 };
  const values = series.flatMap((s) => s.values);
  const format = formatter(props, values);
  const steps = ticks(props.min, Math.max(...values), true);
  const [low, high] = [steps[0], steps.at(-1)];
  const x = (i) => plot.left + (i / (labels.length - 1)) * (plot.right - plot.left);
  const y = (v) => plot.bottom - ((v - low) / (high - low)) * (plot.bottom - plot.top);
  const draw = scene.cue("draw", scene.start + 0.7);

  if (series.length > 1) {
    const legend = scene.add(scene.el, "div", "legend");
    scene.tween(legend, scene.start + 0.3, 0.6, { opacity: [0, 1] });
    series.forEach((s, i) => {
      scene.add(legend, "span", "", s.name).style.setProperty("--color", `var(--chart-${i + 1})`);
    });
  }

  const chart = svg(scene.el, "svg", { class: "line-chart", viewBox: `0 0 ${width} ${height}`, width, height });
  const axes = svg(chart, "g");
  scene.onFrame((t) => (axes.style.opacity = progress(t, scene.start + 0.2, 0.6)));
  const tickFormat = formatter(props, steps);
  for (const step of steps) {
    svg(axes, "line", { class: "gridline", x1: plot.left, x2: plot.right, y1: y(step), y2: y(step) });
    svg(axes, "text", { x: plot.left - 20, y: y(step) + 10, "text-anchor": "end" }, tickFormat(step));
  }
  // Leave out some labels when there are too many to fit.
  const every = Math.ceil((labels.length * Math.max(...labels.map((l) => l.length + 2)) * 15) / (plot.right - plot.left));
  labels.forEach((label, i) => {
    if (i % every === 0) svg(axes, "text", { x: x(i), y: plot.bottom + 48, "text-anchor": "middle" }, label);
  });

  const id = `reveal-${scene.data.id}`;
  const reveal = svg(svg(chart, "clipPath", { id }), "rect", { x: plot.left - 10, y: 0, height });
  scene.onFrame((t) => reveal.setAttribute("width", 10 + (plot.right - plot.left + 4) * progress(t, draw, 1.8, "inOut")));
  const lines = svg(chart, "g", { "clip-path": `url(#${id})` });
  const ends = [];
  series.forEach((s, i) => {
    const color = `var(--chart-${i + 1})`;
    const path = s.values.map((v, n) => `${n ? "L" : "M"}${x(n)} ${y(v)}`).join("");
    if (series.length === 1) {
      svg(lines, "path", { d: `${path}V${plot.bottom}H${plot.left}Z`, fill: color, opacity: 0.12 });
    }
    svg(lines, "path", { class: "line", d: path, stroke: color });
    ends.push({ y: y(s.values.at(-1)), color, text: format(s.values.at(-1)) });
  });

  // Keep the end values apart, with a thin line back to any that had to move.
  let last = -Infinity;
  for (const end of ends.toSorted((a, b) => a.y - b.y)) {
    end.labelY = Math.max(end.y, last + LABEL_GAP);
    last = end.labelY;
  }
  const finish = svg(chart, "g");
  scene.onFrame((t) => (finish.style.opacity = progress(t, draw + 1.6, 0.4)));
  for (const end of ends) {
    if (end.labelY !== end.y) {
      svg(finish, "line", { class: "leader", stroke: end.color, x1: plot.right + 14, y1: end.y, x2: plot.right + 36, y2: end.labelY });
    }
    svg(finish, "circle", { class: "end", cx: plot.right, cy: end.y, r: 13, fill: end.color });
    svg(finish, "text", { class: "end-value", x: plot.right + 42, y: end.labelY + 14 }, end.text);
  }
  if (props.note) {
    const chip = scene.add(scene.el, "div", "chip", props.note);
    scene.tween(chip, scene.cue("note", draw + 2), 0.5, { opacity: [0, 1], scale: [0.7, 1] });
  }
}
