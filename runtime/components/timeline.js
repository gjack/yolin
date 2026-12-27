import { addHeading, itemTimes, progress, roomBelow } from "../parts.js";

// Side by side in a wide video, and one under the other in a narrow one.
export function timeline(scene, { heading, events }) {
  addHeading(scene, heading);
  const times = itemTimes(scene, events.length, scene.start + 0.6, 0.45);
  const across = !scene.narrow;
  const space = across ? 1600 / events.length : Math.min(150, (roomBelow(scene, heading) - 20) / events.length);
  const plot = scene.add(scene.el, "div", "events");

  // The line reaches each event as it appears.
  const line = scene.add(plot, "div", "events-line");
  line.style[across ? "left" : "top"] = `${space / 2}px`;
  scene.onFrame((t) => {
    const reached = times.slice(1).reduce((sum, at) => sum + progress(t, at - 0.35, 0.6, "inOut"), 0);
    line.style[across ? "width" : "height"] = `${reached * space}px`;
  });
  events.forEach((event, i) => {
    const el = scene.add(plot, "div", "event");
    el.style[across ? "width" : "height"] = `${space}px`;
    scene.tween(scene.add(el, "strong", "", event.when), times[i], 0.5, { opacity: [0, 1], [across ? "y" : "x"]: [20, 0] });
    scene.tween(scene.add(el, "div", "dot"), times[i], 0.4, { opacity: [0, 1], scale: [0, 1] });
    scene.tween(scene.add(el, "p", "", event.label), times[i] + 0.15, 0.5, { opacity: [0, 1], [across ? "y" : "x"]: [-20, 0] });
  });
}
