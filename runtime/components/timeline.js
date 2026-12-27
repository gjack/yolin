import { addHeading, itemTimes, progress } from "../parts.js";

const WIDTH = 1600;

export function timeline(scene, { heading, events }) {
  addHeading(scene, heading);
  const times = itemTimes(scene, events.length, scene.start + 0.6, 0.45);
  const column = WIDTH / events.length;
  const plot = scene.add(scene.el, "div", "events");
  plot.style.width = `${WIDTH}px`;

  // The line reaches each event as it appears.
  const line = scene.add(plot, "div", "events-line");
  line.style.left = `${column / 2}px`;
  scene.onFrame((t) => {
    const reached = times.slice(1).reduce((sum, at) => sum + progress(t, at - 0.35, 0.6, "inOut"), 0);
    line.style.width = `${reached * column}px`;
  });
  events.forEach((event, i) => {
    const el = scene.add(plot, "div", "event");
    el.style.width = `${column}px`;
    scene.tween(scene.add(el, "strong", "", event.when), times[i], 0.5, { opacity: [0, 1], y: [20, 0] });
    scene.tween(scene.add(el, "div", "dot"), times[i], 0.4, { opacity: [0, 1], scale: [0, 1] });
    scene.tween(scene.add(el, "p", "", event.label), times[i] + 0.15, 0.5, { opacity: [0, 1], y: [-20, 0] });
  });
}
