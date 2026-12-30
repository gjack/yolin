// Finds text that's cut off, covered or tiny at the moment the stage is showing.

const CUT = 4; // pixels of a line that can be hidden before it counts
const SMALL = 20; // the smallest letters that are easy to read, in a 1080p video

const overlap = (a, b) => ({
  left: Math.max(a.left, b.left), top: Math.max(a.top, b.top),
  right: Math.min(a.right, b.right), bottom: Math.min(a.bottom, b.bottom),
});

function opacity(el) {
  let value = 1;
  for (; el; el = el.parentElement) {
    const style = getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden") return 0;
    value *= Number(style.opacity);
  }
  return value;
}

// What's left of an area once everything around an element has cut its part off.
function windowFor(el, stage, area = stage.getBoundingClientRect()) {
  for (; el && el !== stage; el = el.parentElement) {
    if (getComputedStyle(el).overflow !== "visible") area = overlap(area, el.getBoundingClientRect());
  }
  return area;
}

export function inspect(stage, small = SMALL) {
  const frame = stage.getBoundingClientRect();
  const scale = frame.width / stage.offsetWidth;
  const place = ({ left, top, right, bottom }) =>
    [left - frame.left, top - frame.top, right - frame.left, bottom - frame.top].map((v, i) => v / (i % 2 ? frame.height : frame.width));
  const pill = stage.querySelector(".captions span");
  const caption = pill && opacity(pill) > 0.3 ? pill.getBoundingClientRect() : null;
  const problems = [];
  const walker = document.createTreeWalker(stage.querySelector(".scenes"), NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode, el = node.parentElement;
    if (!node.data.trim() || opacity(el) < 0.3) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    const add = (kind, box) => problems.push({ kind, text: node.data.trim(), box: place(box) });
    const area = windowFor(el, stage);
    // Long code scrolls, so its first and last lines can be halfway out.
    const scrolls = el.closest(".code-view.scrolls");
    for (const { left, right, top, bottom, width, height } of range.getClientRects()) {
      if (width < 2 || height < 2) continue;
      // A line is taller than its letters.
      const line = { left, right, top: top + height * 0.2, bottom: bottom - height * 0.2 };
      if (scrolls) Object.assign(line, { top: Math.max(line.top, area.top), bottom: Math.min(line.bottom, area.bottom) });
      const seen = overlap(line, area);
      const inside = seen.right > seen.left && seen.bottom > seen.top;
      const off = line.left < frame.left - CUT * scale || line.right > frame.right + CUT * scale || line.top < frame.top || line.bottom > frame.bottom;
      const lost = Math.max(right - left - (seen.right - seen.left), line.bottom - line.top - (seen.bottom - seen.top));
      if (inside ? lost > CUT * scale : off && !scrolls) {
        add("cut", inside ? seen : line);
        break;
      }
      if (caption) {
        const both = overlap(seen, caption);
        if (both.right - both.left > CUT * scale && both.bottom > both.top) {
          add("covered", line);
          break;
        }
      }
    }
    // The size it has on screen, whatever has made it smaller.
    const box = range.getBoundingClientRect();
    const lineHeight = range.getClientRects()[0]?.height ?? 0;
    const natural = el.offsetWidth ? el.getBoundingClientRect().width / el.offsetWidth / (el.currentCSSZoom ?? 1) : null;
    const size = natural ? parseFloat(getComputedStyle(el).fontSize) * natural * (el.currentCSSZoom ?? 1) / scale : lineHeight / 1.2 / scale;
    if (box.width > 2 && size < small) add("small", box);
  }
  if (caption && caption.height / scale > 190) problems.push({ kind: "tall-caption", text: pill.textContent, box: place(caption) });
  // The part of each picture that's showing, when it isn't all of it
  const pictures = [...stage.querySelectorAll(".frame img")].filter((img) => opacity(img) >= 0.3).map((img) => {
    const all = img.getBoundingClientRect(), seen = overlap(all, windowFor(img.parentElement, stage));
    return {
      src: img.closest(".frame").dataset.src, box: place(seen),
      part: [(seen.left - all.left) / all.width, (seen.top - all.top) / all.height,
        (seen.right - all.left) / all.width, (seen.bottom - all.top) / all.height],
    };
  }).filter(({ part: [x, y, right, bottom] }) => right > x && bottom > y && (right - x) * (bottom - y) < 0.97);
  return { problems, pictures };
}
