// One sentence at a time, on a pill at the bottom of the screen.

const FADE = 0.15;
const LINGER = 0.2; // stays a moment after the sentence ends

// A wrapped line leaves its box at full width, so fit the pill to the text itself.
function shrinkToText(pill) {
  pill.style.width = "";
  const range = document.createRange();
  range.selectNodeContents(pill);
  const scale = pill.getBoundingClientRect().width / pill.offsetWidth;
  if (!scale) return; // captions are hidden
  const style = getComputedStyle(pill);
  const padding = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
  pill.style.width = `${Math.ceil(range.getBoundingClientRect().width / scale + padding) + 1}px`;
}

export function createCaptions(timeline) {
  const el = document.createElement("div");
  el.className = "captions";
  const pill = document.createElement("span");
  el.append(pill);
  const sentences = timeline.scenes.flatMap((scene) => scene.sentences);

  return {
    el,
    setVisible(visible) {
      el.hidden = !visible;
      if (visible) shrinkToText(pill);
    },
    update(t) {
      const current = sentences.findLast((s) => t >= s.start - FADE);
      const end = current ? current.end + LINGER : 0;
      const showing = current && t < end;
      pill.style.opacity = showing
        ? Math.min(1, (t - current.start + FADE) / FADE, (end - t) / FADE)
        : 0;
      if (showing && pill.textContent !== current.text) {
        pill.textContent = current.text;
        shrinkToText(pill);
      }
    },
  };
}
