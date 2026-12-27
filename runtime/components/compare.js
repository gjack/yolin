import { addHeading, formatter, progress } from "../parts.js";


export function compare(scene, props) {
  addHeading(scene, props.heading);
  const largest = Math.max(props.before.value, props.after.value);
  const format = formatter(props, [props.before.value, props.after.value]);
  const before = scene.cue("before", scene.start + 0.5);
  const after = scene.cue("after", before + 1);
  // Taller bars when there's height to spare
  const height = 330 + Math.min(220, Math.max(0, scene.room.height - 810));
  const columns = scene.add(scene.el, "div", "compare");
  columns.style.gridTemplateRows = `${height + 104}px auto`;
  for (const [name, at] of [["before", before], ["after", after]]) {
    const { label, value } = props[name];
    const column = scene.add(columns, "div", `column ${name}`);
    const top = scene.add(column, "div", "column-top");
    const number = scene.add(top, "strong");
    const bar = scene.add(top, "div", "column-bar");
    scene.add(column, "span", "", label);
    scene.tween(column, at, 0.5, { opacity: [0, 1] });
    scene.onFrame((t) => {
      const p = progress(t, at, 1.1);
      bar.style.height = `${(value / largest) * height * p}px`;
      number.textContent = format(value * p);
    });
  }
  if (props.note) {
    const chip = scene.add(scene.el, "div", "chip", props.note);
    scene.tween(chip, scene.cue("note", after + 1.2), 0.5, { opacity: [0, 1], scale: [0.7, 1] });
  }
}
