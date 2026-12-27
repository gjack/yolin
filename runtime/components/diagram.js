import { addHeading, itemTimes, progress, svg } from "../parts.js";

// yolin/diagram.py works out where everything goes. This draws it, box by box.
export function diagram(scene, { heading, layouts }) {
  addHeading(scene, heading);
  const { boxes, arrows, font, direction, shift, width, height, zoom } = layouts[scene.shape];
  // Leave time for the last box and its arrows before the scene ends.
  const pace = Math.min(0.45, (scene.data.end - scene.start - 2.4) / boxes.length);
  const times = itemTimes(scene, boxes.length, scene.start + 0.6, Math.max(0.1, pace));
  const shownAt = Object.fromEntries(boxes.map((box, i) => [box.id, times[i]]));

  const plot = scene.add(scene.el, "div", `diagram ${direction}`);
  plot.style.cssText = `width: ${width}px; height: ${height}px; font-size: ${font}px; zoom: ${zoom}`;
  const inner = scene.add(plot, "div", "diagram-inner");
  inner.style.translate = `${shift[0]}px ${shift[1]}px`;
  const lines = svg(inner, "svg", { width: 1, height: 1 });

  boxes.forEach((box, i) => {
    const el = scene.add(inner, "div", "box");
    el.dataset.box = box.id; // lets style.css pick out one box
    el.style.cssText = `left: ${box.x}px; top: ${box.y}px; width: ${box.width}px; height: ${box.height}px`;
    if (box.color) el.style.setProperty("--color", `var(--chart-${box.color})`);
    scene.add(el, "strong", "", box.label);
    if (box.note) scene.add(el, "span", "", box.note);
    scene.tween(el, times[i], 0.5, { opacity: [0, 1], scale: [0.85, 1] });
  });

  // An arrow draws itself once both of its boxes are there, or at its own cue.
  arrows.forEach((arrow, i) => {
    const ready = Math.max(shownAt[arrow.from], shownAt[arrow.to]);
    const at = scene.cue(`arrow-${i + 1}`, ready + 0.2);
    const line = svg(lines, "path", { class: "arrow", d: arrow.path, pathLength: 1 });
    const tips = arrow.tips.map(({ x, y, angle }) =>
      svg(lines, "path", { class: "tip", d: "M0 0L-22 -12V12Z", transform: `translate(${x} ${y}) rotate(${angle})` }),
    );
    scene.onFrame((t) => {
      line.style.strokeDashoffset = 1 - progress(t, at, 0.6, "inOut");
      line.style.opacity = t > at ? 1 : 0;
      tips[0].style.opacity = progress(t, at + 0.5, 0.15);
      if (tips[1]) tips[1].style.opacity = progress(t, at, 0.15);
    });
    if (arrow.label) {
      const label = scene.add(inner, "span", "arrow-label", arrow.label.text);
      label.style.left = `${arrow.label.x}px`;
      label.style.top = `${arrow.label.y}px`;
      scene.tween(label, at + 0.35, 0.4, { opacity: [0, 1] });
    }
  });
}
