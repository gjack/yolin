// A potted plant that wilts. Used by both scenes.
import { svg } from "/runtime/parts.js";

const mix = (from, to, p) => from + (to - from) * p;
const LEAF = "M0 0C30 -46 104 -52 150 0C104 34 30 30 0 0Z";

// Draws a plant standing at 0, 0 and returns a function that sets how wilted
// it is, from 0 to 1, and how far it leans in the breeze.
export function plant(parent) {
  const stem = svg(parent, "path", { fill: "none", "stroke-width": 14, "stroke-linecap": "round" });
  const leaves = [0.3, 0.42, 0.56, 0.68, 0.82, 0.94, 1].map((at, i) => ({
    at,
    side: i % 2 ? 1 : -1,
    size: mix(1.15, 0.72, at),
    el: svg(parent, "path", { d: LEAF }),
  }));
  svg(parent, "path", { d: "M-92 0H92L70 132Q68 142 58 142H-58Q-68 142 -70 132Z", fill: "#c8643c" });
  svg(parent, "rect", { x: -104, y: -16, width: 208, height: 36, rx: 8, fill: "#dd7a4f" });

  return (wilted, breeze = 0) => {
    const points = [
      [0, -10],
      [breeze * 4, -150],
      [mix(0, 70, wilted) + breeze * 12, mix(-280, -270, wilted)],
      [mix(0, 200, wilted) + breeze * 22, mix(-370, -200, wilted)],
    ];
    const along = (t, axis) => {
      const u = 1 - t;
      return u ** 3 * points[0][axis] + 3 * u * u * t * points[1][axis]
        + 3 * u * t * t * points[2][axis] + t ** 3 * points[3][axis];
    };
    const green = `color-mix(in oklab, #35a35a, #b3924a ${wilted * 80}%)`;
    stem.setAttribute("d", `M${points[0]}C${points.slice(1).join(" ")}`);
    stem.style.stroke = green;
    for (const { at, side, size, el } of leaves) {
      const droop = mix(-32, 62, wilted) + breeze * 5 * side;
      el.setAttribute("transform",
        `translate(${along(at, 0)} ${along(at, 1)}) scale(${side * size} ${size}) rotate(${droop})`);
      el.style.fill = green;
      el.style.filter = side > 0 ? "" : "brightness(0.9)";
    }
  };
}
