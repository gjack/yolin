// The sun sets, each plant gets its water in the dark, and the sun comes back up.
import { addHeading, itemTimes, progress, random, roomBelow, svg } from "/runtime/parts.js";
import { plant } from "./plant.js";

export default function (scene, { data }) {
  addHeading(scene, data.heading);
  const WIDTH = Math.min(1640, scene.room.width);
  const HEIGHT = Math.min(scene.narrow ? 800 : 640, roomBelow(scene, data.heading) - 50);
  const GROUND = HEIGHT - 80;
  const margin = scene.narrow ? 60 : 100;
  const sunset = scene.cue("sunset", scene.start + 1);
  const times = itemTimes(scene, data.plants, sunset + 3, 0.5);
  const morning = scene.cue("morning", scene.end);
  const night = (t) => progress(t, sunset, 3, "inOut") - progress(t, morning, 2.2, "inOut");

  const frame = scene.add(scene.el, "div", "frame night");
  scene.tween(frame, scene.start + 0.15, 0.8, { opacity: [0, 1], y: [50, 0] });
  frame.style.cssText = `width: ${WIDTH}px; height: ${HEIGHT}px`;
  const sky = svg(frame, "svg", { viewBox: `0 0 ${WIDTH} ${HEIGHT}` });
  svg(sky, "rect", { width: WIDTH, height: HEIGHT, fill: "#8fd0f5" });
  const dark = svg(sky, "rect", { width: WIDTH, height: HEIGHT, fill: "#0d1840" });
  // A warm glow along the ground while the sun is low
  const id = `glow-${scene.data.id}`;
  const gradient = svg(sky, "linearGradient", { id, x2: 0, y2: 1 });
  svg(gradient, "stop", { offset: 0.1, "stop-color": "#ff9d5c", "stop-opacity": 0 });
  svg(gradient, "stop", { offset: 0.85, "stop-color": "#ff9d5c" });
  const glow = svg(sky, "rect", { width: WIDTH, height: HEIGHT, fill: `url(#${id})` });

  const next = random(7);
  const stars = Array.from({ length: 90 }, () => ({
    el: svg(sky, "circle", { cx: next() * WIDTH, cy: next() * GROUND * 0.8, r: 1.5 + next() * 2.5, fill: "#fff" }),
    speed: 1 + next() * 2,
    phase: next() * 6.3,
  }));
  const sun = svg(sky, "circle", { r: 62, fill: "#ffd75e" });
  const moon = svg(sky, "g");
  svg(moon, "path", { d: "M20 -58A60 60 0 1 0 50 36A48 48 0 1 1 20 -58Z", fill: "#f4efd8" });
  const ground = svg(sky, "rect", { y: GROUND, width: WIDTH, height: HEIGHT - GROUND });

  const plants = times.map((at, i) => {
    const x = ((i + 0.5) / times.length) * (WIDTH - 2 * margin) + margin;
    const drops = Array.from({ length: 9 }, (_, n) => ({
      el: svg(sky, "ellipse", { rx: 5, ry: 11, fill: "#7cc8ff" }),
      at: at + n * 0.14,
      x: x + [-30, 18, -6, 34, -18][n % 5],
    }));
    const pose = plant(svg(sky, "g", { transform: `translate(${x} ${GROUND - 78}) scale(0.6)` }));
    return { at, drops, pose, phase: i };
  });

  scene.onFrame((t) => {
    const p = night(t);
    glow.style.opacity = Math.sin(Math.PI * p);
    dark.style.opacity = p;
    ground.style.fill = `color-mix(in oklab, #b98a5e, #2a2546 ${p * 85}%)`;
    // It sets on the right and rises on the left.
    sun.setAttribute("transform", `translate(${WIDTH * (t < morning ? 0.72 + 0.073 * p : 0.256 - 0.073 * p)} ${130 + HEIGHT * p})`);
    const up = progress(t, sunset + 1.2, 2.6) - progress(t, morning - 0.4, 1.6, "inOut");
    moon.setAttribute("transform", `translate(${WIDTH / 2} ${HEIGHT + 60 - (HEIGHT - 60) * up})`);
    for (const { el, speed, phase } of stars) {
      el.style.opacity = progress(p, 0.6, 0.4, "linear") * (0.6 + 0.4 * Math.sin(t * speed + phase));
    }
    for (const { at, drops, pose, phase } of plants) {
      pose(0.75 * (1 - progress(t, at + 0.7, 1.8, "inOut")), Math.sin(t * 1.4 + phase));
      for (const drop of drops) {
        const fall = (t - drop.at) / 0.55;
        drop.el.setAttribute("cx", drop.x);
        drop.el.setAttribute("cy", GROUND - 410 + 320 * fall * fall);
        drop.el.style.opacity = fall > 0 && fall < 1 ? 1 : 0;
      }
    }
  });
}
