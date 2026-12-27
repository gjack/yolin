import { addHeading, formatter, itemTimes, progress, ticks } from "../parts.js";

export function numberLine(scene, props) {
  addHeading(scene, props.heading);
  const { min, max, markers, range } = props;
  const width = scene.narrow ? 740 : 1480;
  const tooClose = scene.narrow ? 250 : 330; // these markers take turns above and below the line
  const draw = scene.cue("draw", scene.start + 0.4);
  const place = (value) => ((value - min) / (max - min)) * width;

  const order = markers.map((marker, i) => i).sort((a, b) => markers[a].at - markers[b].at);
  const crowded = order.some((m, i) => i && place(markers[m].at) - place(markers[order[i - 1]].at) < tooClose);
  let legend;
  if (range?.label && crowded) legend = scene.add(scene.el, "div", "legend band-legend");
  const plot = scene.add(scene.el, "div", "number-line");
  plot.style.width = `${width}px`;
  plot.classList.toggle("crowded", crowded);
  if (range) {
    const band = scene.add(plot, "div", "band");
    band.style.left = `${place(range.from)}px`;
    band.style.width = `${place(range.to) - place(range.from)}px`;
    const start = draw + 0.9;
    scene.onFrame((t) => band.style.setProperty("--progress", progress(t, start, 0.7)));
    if (range.label) {
      // Markers below the line would run into the label, so it goes in a legend instead.
      const label = legend
        ? scene.add(legend, "span", "", range.label)
        : scene.add(plot, "p", "band-label", range.label);
      if (!legend) label.style.left = `${(place(range.from) + place(range.to)) / 2}px`;
      scene.tween(label, start + 0.3, 0.5, { opacity: [0, 1] });
    }
  }
  const axis = scene.add(plot, "div", "axis");
  scene.onFrame((t) => axis.style.setProperty("--progress", progress(t, draw, 1.2, "inOut")));
  const steps = ticks(min, max);
  const tickFormat = formatter(props, steps);
  // A marker below the line would cover the tick at its own spot, and says the same number.
  const below = markers.filter((_, i) => crowded && order.indexOf(i) % 2 === 1).map((m) => place(m.at));
  for (const value of steps) {
    if (below.some((x) => Math.abs(x - place(value)) < 40)) continue;
    const tick = scene.add(plot, "span", "tick", tickFormat(value));
    tick.style.left = `${place(value)}px`;
    scene.tween(tick, draw + 0.2 + (place(value) / width) * 0.8, 0.4, { opacity: [0, 1] });
  }

  const times = itemTimes(scene, markers.length, draw + 1.2, 0.5);
  markers.forEach((marker, i) => {
    const el = scene.add(plot, "div", "marker");
    el.style.left = `${place(marker.at)}px`;
    el.style.setProperty("--color", `var(--chart-${marker.color})`);
    el.classList.toggle("below", crowded && order.indexOf(i) % 2 === 1);
    const text = scene.add(el, "div", "marker-text");
    scene.add(text, "strong", "", formatter(props, [marker.at])(marker.at));
    scene.add(text, "span", "", marker.label);
    scene.tween(text, times[i] + 0.15, 0.5, { opacity: [0, 1], y: [el.matches(".below") ? -24 : 24, 0] });
    const stem = scene.add(el, "div", "stem");
    scene.onFrame((t) => stem.style.setProperty("--progress", progress(t, times[i], 0.4)));
    scene.tween(scene.add(el, "div", "dot"), times[i], 0.4, { opacity: [0, 1], scale: [0, 1] });
  });
}
