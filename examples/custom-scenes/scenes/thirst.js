// A plant wilts as its soil dries out, then recovers when it's watered.
import { addHeading, progress, svg } from "/runtime/parts.js";
import { plant } from "./plant.js";

export default function (scene, { data }) {
  addHeading(scene, data.heading);
  const dry = scene.cue("dry", scene.start + 1);
  const water = scene.cue("water", dry + 4);
  const recover = scene.cue("recover", water + 1.5);

  const moisture = (t) =>
    data.wet + (data.dry - data.wet) * progress(t, dry, 3, "inOut")
    + (data.wet - data.dry) * progress(t, water + 0.8, 2.6, "inOut");
  const wilted = (t) => progress(t, dry + 0.4, 3, "inOut") - progress(t, recover, 2.4, "inOut");

  const picture = svg(scene.el, "svg", { class: "thirst", viewBox: scene.narrow ? "210 0 1050 660" : "0 0 1500 660", width: 1500, height: 660 });
  scene.onFrame((t) => (picture.style.opacity = progress(t, scene.start + 0.2, 0.7)));
  svg(picture, "ellipse", { class: "shadow", cx: 480, cy: 642, rx: 240, ry: 14 });

  const drops = Array.from({ length: 18 }, (_, i) => ({
    el: svg(picture, "path", { class: "drop", d: "M0 -18C10 -2 13 4 13 10A13 13 0 0 1 -13 10C-13 4 -10 -2 0 -18Z" }),
    at: water + i * 0.13,
    x: 480 + [-46, 30, -14, 52, -34, 10][i % 6],
  }));
  const pose = plant(svg(picture, "g", { transform: "translate(480 500)" }));
  scene.onFrame((t) => {
    pose(wilted(t), Math.sin(t * 1.7));
    for (const { el, at, x } of drops) {
      const p = (t - at) / 0.6;
      el.setAttribute("transform", `translate(${x} ${60 + 420 * p * p})`);
      el.style.opacity = p > 0 && p < 1 ? Math.min(1, p * 6, (1 - p) * 6) : 0;
    }
  });

  // Soil moisture, as a tube that empties and fills.
  const [top, height] = [130, 400];
  svg(picture, "text", { class: "name", x: 1040, y: 84 }, "Soil moisture");
  svg(picture, "rect", { class: "tube", x: 1000, y: top, width: 80, height, rx: 40 });
  const clip = svg(svg(picture, "clipPath", { id: `tube-${scene.data.id}` }), "rect", { x: 1000, width: 80, height });
  const fill = svg(picture, "rect", { x: 1000, y: top, width: 80, height, rx: 40, "clip-path": `url(#tube-${scene.data.id})` });
  const limit = top + height * (1 - data.limit / 100);
  svg(picture, "line", { class: "limit", x1: 980, x2: 1100, y1: limit, y2: limit });
  svg(picture, "text", { class: "limit-name", x: 980 - 16, y: limit + 11 }, "Too dry");
  const number = svg(picture, "text", { class: "value", x: 1120 });
  scene.onFrame((t) => {
    const value = moisture(t);
    const y = top + height * (1 - value / 100);
    clip.setAttribute("y", y);
    fill.style.fill = value < data.limit ? "var(--chart-2)" : "var(--chart-1)";
    number.textContent = `${Math.round(value)}%`;
    number.setAttribute("y", y + 24);
  });
}
