// Seeds appear in the spiral that real sunflowers use, then turn gently.
import { addHeading, progress, roomBelow, svg } from "/runtime/parts.js";

export default function (scene, { data }) {
  addHeading(scene, data.heading);
  const grow = scene.cue("grow", scene.start + 0.6);
  const size = Math.min(scene.room.width, roomBelow(scene, data.heading));
  const flower = svg(scene.el, "svg", { viewBox: "-400 -400 800 800", width: size, height: size });
  const petals = svg(flower, "g");
  const center = svg(flower, "circle", { class: "center" });
  const seeds = svg(flower, "g");
  const petal = Array.from({ length: 21 }, (_, i) =>
    svg(petals, "ellipse", { cx: 0, cy: -285, rx: 42, ry: 105, class: "petal", "data-turn": (i * 360) / 21 }));
  const seed = Array.from({ length: data.seeds }, (_, i) => {
    const angle = i * 2.39996; // the golden angle
    const far = 205 * Math.sqrt((i + 0.5) / data.seeds);
    return svg(seeds, "circle", { cx: far * Math.cos(angle), cy: far * Math.sin(angle), class: i % 3 ? "seed" : "seed light" });
  });
  scene.onFrame((t) => {
    petal.forEach((el, i) => {
      const open = progress(t, grow + 1.6 + i * 0.05, 0.8);
      el.setAttribute("transform", `rotate(${el.dataset.turn}) translate(0 ${-20 + 20 * open}) scale(${open})`);
    });
    center.setAttribute("r", 215 * progress(t, grow, 2));
    seed.forEach((el, i) => el.setAttribute("r", 8.5 * progress(t, grow + (i / data.seeds) * 2, 0.4)));
    petals.setAttribute("transform", `rotate(${(t - scene.start) * 2})`);
    seeds.setAttribute("transform", `rotate(${(t - scene.start) * -3})`);
  });
}
