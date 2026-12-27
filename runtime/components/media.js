import { addHeading, roomBelow } from "../parts.js";

export function media(scene, { media: info, heading, zoom }) {
  const at = scene.start;
  addHeading(scene, heading);
  const { frame, picture } = scene.media(scene.el, info, Math.min(1500, scene.room.width), roomBelow(scene, heading) - 53);
  scene.tween(frame, at + 0.15, 0.9, { opacity: [0, 1], y: [60, 0] });
  const target = zoom ?? { x: 0.5, y: 0.5, scale: 1.8 };
  picture.style.transformOrigin = `${target.x * 100}% ${target.y * 100}%`;
  const zoomIn = scene.cue("zoom");
  const zoomOut = scene.cue("zoom-out");
  if (zoomIn !== undefined) {
    scene.tween(picture, zoomIn, 1.3, { scale: [1, target.scale] }, "inOut");
    if (zoomOut !== undefined)
      scene.tween(picture, zoomOut, 1.3, { scale: [target.scale, 1] }, "inOut");
  }
}
