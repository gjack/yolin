import { addHeading, itemTimes, progress, roomBelow } from "../parts.js";

const LARGEST = 40;
const LARGEST_NARROW = 48; // these are watched on phones
const COMFORTABLE = 32; // scroll rather than go smaller than this to fit more lines
const LINE = 1.55; // line height
const CHARACTER = 0.62; // width of a character, compared with the font size
const PADDING = 28;

export function code(scene, { heading, title, first, lines, steps, typing }) {
  addHeading(scene, heading);
  const lengths = lines.map((line) => line.reduce((sum, [, text]) => sum + text.length, 0));
  const digits = String(first + lines.length - 1).length;
  const hasNotes = steps.some((step) => step.note);
  const width = Math.min(1600, scene.room.width);
  const forNotes = !hasNotes ? 0 : scene.narrow ? 136 : 88; // notes can take two lines when narrow
  const room = roomBelow(scene, heading) - 50 - (title ? 64 : 0) - forNotes - 2 * PADDING;

  // As large as the longest line allows, scrolling if there are too many lines.
  const columns = Math.max(scene.narrow ? 24 : 36, ...lengths) + digits + 5;
  const toFitWidth = (width - 2 * PADDING) / (columns * CHARACTER);
  const toFitHeight = room / (lines.length * LINE);
  const size = Math.floor(Math.min(scene.narrow ? LARGEST_NARROW : LARGEST, toFitWidth, Math.max(COMFORTABLE, toFitHeight)));
  const lineHeight = Math.round(size * LINE);
  const visible = Math.min(lines.length, Math.floor(room / lineHeight));

  const panel = scene.add(scene.el, "div", "code-panel");
  scene.tween(panel, scene.start + 0.15, 0.8, { opacity: [0, 1], y: [50, 0] });
  if (title) scene.add(panel, "div", "code-title", title);
  const view = scene.add(panel, "div", "code-view");
  view.style.height = `${visible * lineHeight + 2 * PADDING}px`;
  if (visible < lines.length) view.classList.add("scrolls");
  const text = scene.add(view, "div", "code-text");
  text.style.cssText = `font-size: ${size}px; line-height: ${lineHeight}px; top: ${PADDING}px`;
  const band = scene.add(text, "div", "code-band");
  const rows = lines.map((line, i) => {
    const row = scene.add(text, "div", "code-line");
    row.style.height = `${lineHeight}px`;
    scene.add(row, "span", "code-line-number", first + i).style.width = `${digits + 1}ch`;
    const content = scene.add(row, "span", "code-content");
    for (const [kind, part] of line) scene.add(content, "span", kind && `code-${kind}`, part);
    return { row, content };
  });

  // Typing takes until the first step, or most of the scene, at a believable speed.
  const total = lengths.reduce((sum, length) => sum + length + 1, 0);
  const typeAt = scene.cue("type", scene.start + 0.9);
  const until = scene.cue("item-1", scene.data.end - 1) - 0.3;
  const typeFor = Math.max(0.5, Math.min(total / 24, until - typeAt));
  const caret = typing && scene.add(text, "div", "code-caret");
  if (caret) caret.style.height = `${lineHeight}px`;
  const starts = [];
  lengths.reduce((sum, length) => (starts.push(sum), sum + length + 1), 0);

  const times = itemTimes(scene, steps.length, typing ? typeAt + typeFor + 0.5 : scene.start + 1.2, 2);
  const last = lines.length - visible;
  const clamp = (line) => Math.min(last, Math.max(0, line));
  // Center the step's lines, or start from the first of them if they don't all fit.
  const scrollTo = (step) => {
    const count = step.to - step.from + 1;
    return clamp(count > visible ? step.from : step.from - (visible - count) / 2);
  };

  const notes = hasNotes && scene.add(scene.el, "div", "code-notes");
  steps.forEach((step, i) => {
    if (!step.note) return;
    const note = scene.add(notes, "p", "", step.note);
    scene.onFrame((t) => {
      const leaving = i + 1 < steps.length ? progress(t, times[i + 1] - 0.15, 0.25) : 0;
      note.style.opacity = progress(t, times[i], 0.4) * (1 - leaving);
    });
  });

  scene.onFrame((t) => {
    let scroll = 0;
    if (typing) {
      const typed = Math.floor(total * progress(t, typeAt, typeFor, "linear"));
      const done = typed >= total;
      const at = Math.max(0, starts.findLastIndex((start) => start <= typed));
      rows.forEach(({ row, content }, i) => {
        row.style.visibility = done || i <= at ? "" : "hidden";
        content.style.clipPath = done || i < at ? "" : `inset(0 calc(100% - ${typed - starts[i]}ch) 0 0)`;
      });
      const column = Math.min(typed - starts[at], lengths[at]);
      caret.style.top = `${at * lineHeight}px`;
      caret.style.left = `calc(${digits + 3}ch + ${column}ch)`;
      caret.style.opacity = t >= typeAt - 0.4 && t < typeAt + typeFor + 0.4 ? 1 : 0;
      // Ease along with the line being typed instead of jumping to it.
      const along = at + (typed - starts[at]) / (lengths[at] + 1);
      scroll = clamp(along - visible + 1);
    }
    let from = 0;
    let to = lines.length - 1;
    let shown = 0;
    steps.forEach((step, i) => {
      const p = progress(t, times[i], 0.6, "inOut");
      if (!p) return;
      from += (step.from - from) * p;
      to += (step.to - to) * p;
      scroll += (scrollTo(step) - scroll) * p;
      shown = Math.max(shown, p);
    });
    text.style.transform = `translateY(${-scroll * lineHeight}px)`;
    band.style.top = `${from * lineHeight}px`;
    band.style.height = `${(to - from + 1) * lineHeight}px`;
    band.style.opacity = shown;
    rows.forEach(({ row }, i) => {
      const inside = Math.max(0, Math.min(1, i - from + 1, to - i + 1));
      row.style.opacity = 1 - 0.62 * shown * (1 - inside);
    });
  });
}
