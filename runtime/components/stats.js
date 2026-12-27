import { addHeading, formatter, itemTimes, progress } from "../parts.js";

// Two or three big numbers that belong together, all the same size.
export function stats(scene, props) {
  addHeading(scene, props.heading);
  const { items } = props;
  const count = scene.cue("count-up", scene.start + 0.5);
  const times = itemTimes(scene, items.length, count, 0.35);
  const formats = items.map((item) => formatter(item, [item.from, item.to]));
  const longest = Math.max(...items.flatMap((item, i) => [item.from, item.to].map((n) => formats[i](n).length)));
  const room = scene.narrow ? scene.room.width : scene.room.width / items.length - 120;
  const size = Math.round(Math.min(scene.narrow ? 170 : 220, room / (longest * 0.6)));

  const list = scene.add(scene.el, "div", "stats");
  items.forEach((item, i) => {
    const figure = scene.add(list, "div", "figure");
    if (!scene.narrow) figure.style.width = `${scene.room.width / items.length}px`;
    const number = scene.add(figure, "div", "number");
    number.style.setProperty("--number-size", `${size}px`);
    scene.tween(number, times[i] - 0.2, 0.6, { opacity: [0, 1], scale: [0.85, 1] });
    scene.onFrame((t) => {
      number.textContent = formats[i](item.from + (item.to - item.from) * progress(t, times[i], 1.6));
    });
    scene.tween(scene.add(figure, "p", "label", item.label), times[i], 0.7, { opacity: [0, 1], y: [24, 0] });
  });
  if (props.note) {
    const chip = scene.add(scene.el, "div", "chip", props.note);
    scene.tween(chip, scene.cue("note", times.at(-1) + 1.8), 0.5, { opacity: [0, 1], scale: [0.7, 1] });
  }
}
