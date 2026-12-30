import { headingSize } from "./title.js";

export function drawLogo(scene, parent, { src, width, height, ring }, tallest, widest) {
  const fit = Math.min(tallest / height, widest / width);
  const img = scene.add(parent, "img", ring ? "logo ring" : "logo");
  img.src = src;
  img.alt = "";
  img.style.width = `${Math.round(width * fit)}px`;
  img.style.height = `${Math.round(height * fit)}px`;
  scene.loading.push(img.decode());
  return img;
}

// Who made the video, and where to find them.
export function closing(scene, { name, logo, message, links }) {
  const at = scene.start;
  if (logo) {
    const img = drawLogo(scene, scene.el, logo, 250, Math.min(720, scene.room.width));
    scene.tween(img, at + 0.1, 0.8, { opacity: [0, 1], scale: [0.7, 1] });
  }
  const h1 = scene.add(scene.el, "h1", "", name);
  h1.style.fontSize = `${headingSize(name, logo ? 108 : 148, scene.room.width)}px`;
  scene.tween(h1, at + 0.35, 0.8, { opacity: [0, 1], y: [40, 0] });
  if (message) scene.tween(scene.add(scene.el, "p", "", message), at + 0.6, 0.8, { opacity: [0, 1], y: [30, 0] });
  if (links?.length) {
    const row = scene.add(scene.el, "div", "links");
    const from = scene.cue("links", at + 0.9);
    links.forEach((link, i) => scene.tween(scene.add(row, "span", "", link), from + i * 0.15, 0.6, { opacity: [0, 1], y: [24, 0] }));
  }
}
