// Confetti thrown from both sides. Where each piece is follows from the time alone.

import { element, random } from "./parts.js";

const LENGTH = 4.5; // seconds until the last pieces are gone
const COLORS = ["--accent", "--highlight", "--chart-1", "--chart-2", "--chart-3", "--chart-4"];

export function confetti(scene, at, count) {
  const { width, height } = scene.size;
  const canvas = element("canvas", "fx-confetti");
  canvas.width = width;
  canvas.height = height;
  scene.el.append(canvas);

  const next = random(7);
  const between = (from, to) => from + (to - from) * next();
  const pieces = Array.from({ length: count }, (_, i) => {
    const left = i % 2 === 0;
    const angle = between(38, 80) * (Math.PI / 180);
    const speed = between(1.6, 3.6) * height;
    return {
      x: left ? -20 : width + 20,
      y: height * 0.85,
      across: Math.cos(angle) * speed * (left ? 1 : -1) * Math.min(1, (width / height) * 0.8),
      up: Math.sin(angle) * speed,
      fall: between(0.24, 0.42) * height,
      sway: between(10, 40),
      turn: between(2, 6),
      phase: between(0, 2 * Math.PI),
      long: between(16, 30),
      wide: between(9, 15),
      late: between(0, 0.25),
      color: Math.floor(i / 2) % COLORS.length,
    };
  });

  scene.onFrame((t) => {
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, width, height);
    if (t <= at || t >= at + LENGTH) return;
    const theme = getComputedStyle(canvas);
    const colors = COLORS.map((name) => theme.getPropertyValue(name).trim());
    ctx.globalAlpha = Math.min(1, (at + LENGTH - t) / 0.8);
    for (const piece of pieces) {
      const age = t - at - piece.late;
      if (age <= 0) continue;
      // The air stops the throw quickly, and then it flutters down.
      const thrown = (1 - Math.exp(-3.2 * age)) / 3.2;
      const falling = piece.fall * (age - (1 - Math.exp(-2 * age)) / 2);
      ctx.save();
      ctx.translate(
        piece.x + piece.across * thrown + piece.sway * Math.sin(piece.phase + 2.5 * age),
        piece.y - piece.up * thrown + falling,
      );
      ctx.rotate(piece.phase + piece.turn * age * 0.6);
      ctx.scale(1, Math.cos(piece.phase + piece.turn * 1.7 * age)); // seen from the side as it turns
      ctx.fillStyle = colors[piece.color];
      ctx.fillRect(-piece.long / 2, -piece.wide / 2, piece.long, piece.wide);
      ctx.restore();
    }
  });
}
