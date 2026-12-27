import { formatter, progress } from "../parts.js";

export function stat(scene, props) {
  const at = scene.start;
  const count = scene.cue("count-up", at + 0.3);
  const format = formatter(props, [props.from, props.to]);
  const number = scene.add(scene.el, "div", "number");
  const longest = Math.max(format(props.from).length, format(props.to).length);
  number.style.setProperty("--number-size", `${Math.round(Math.min(300, scene.room.width / (longest * 0.6)))}px`);
  scene.tween(number, at + 0.1, 0.7, { opacity: [0, 1], scale: [0.85, 1] });
  scene.onFrame((t) => {
    const value = props.from + (props.to - props.from) * progress(t, count, 1.8);
    number.textContent = format(value);
  });
  const label = scene.add(scene.el, "p", "label", props.label);
  scene.tween(label, at + 0.4, 0.8, { opacity: [0, 1], y: [30, 0] });
  if (props.note) {
    const chip = scene.add(scene.el, "div", "chip", props.note);
    scene.tween(chip, scene.cue("note", count + 1.8), 0.5, { opacity: [0, 1], scale: [0.7, 1] });
  }
}
