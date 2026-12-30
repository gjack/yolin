"""Checks on wide, vertical and square videos, in a real browser."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from yolin import timeline, voice
from yolin.server import Server
from yolin.shapes import SHAPES

LABEL = "A fairly long label here"
SCENES = {
    "closing": {"name": "The Balcony Gardening Club", "message": "Thanks for watching, and happy gardening to all of you",
                "links": ["balcony-gardening-club.example", "@balconygardeningclub", "youtube.example/balcony"]},  # as much as each of these allows
    "title": {"heading": "A rather long title that keeps going until it has about eighty letters in it",
              "subheading": "And a subheading that is also on the long side of things"},
    "stat": {"to": 1234567, "prefix": "$", "label": "saved across every plant", "note": "More than last year"},
    "stats": {"items": [{"to": 1234567, "prefix": "$", "label": "saved across every single plant"}] * 3, "note": LABEL},
    "summary": {"items": [{"text": f"{LABEL} with more", "note": f"{LABEL} and even more words"}] * 5, "next": LABEL},
    "timeline": {"events": [{"when": "January 2025", "label": "Something quite long happened then"}] * 6},
    "bars": {"items": [{"label": f"{LABEL} {n}", "value": 1234 + n} for n in range(8)]},
    "progress": {"items": [{"label": f"{LABEL} and more words", "value": 60, "note": LABEL}] * 4},
    "stacked-bars": {"parts": ["Early morning", "Late afternoon", "Evening hours", "Night time"],
                     "rows": [{"label": LABEL, "values": [1200, 900, 700, 300]}] * 5},
    "compare": {"before": {"label": LABEL, "value": 1234567}, "after": {"label": LABEL, "value": 5},
                "note": LABEL},
    "status": {"items": [{"text": f"{LABEL} with more", "note": LABEL, "status": "doing"}] * 6},
    "checklist": {"items": [{"text": "Remember to do this rather long thing first"}] * 7},
}
# How far each scene goes past the space it has, in pixels
OVERFLOW = """({ room, padding: [top, side] }) => [...document.querySelectorAll(".scene")].map((el) => {
  el.style.display = "";
  el.classList.add("measuring");
  const boxes = [...el.querySelectorAll("*")].map((e) => e.getBoundingClientRect()).filter((b) => b.width && b.height);
  return [el.dataset.scene, Math.round(Math.max(
    side - Math.min(...boxes.map((b) => b.left)), Math.max(...boxes.map((b) => b.right)) - side - room[0],
    top - Math.min(...boxes.map((b) => b.top)), Math.max(...boxes.map((b) => b.bottom)) - top - room[1]))];
})"""


class ShapesTest(unittest.TestCase):
    def test_full_scenes_fit_every_shape(self):
        from playwright.sync_api import sync_playwright

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        project = Path(folder.name).resolve()
        scenes = [{"id": name, "component": name, "sentences": [{"text": "Hello."}],
                   "props": props if name in ("title", "stat", "closing") else {"heading": "A heading long enough to wrap", **props}}
                  for name, props in SCENES.items()]
        (project / "storyboard.json").write_text(json.dumps({"title": "T", "music": None, "scenes": scenes}))
        silence = np.zeros(voice.RATE, dtype=np.float32)
        built = timeline.build(project, lambda text, name, speed: silence)
        server = Server(project)
        server.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            for name, shape in SHAPES.items():
                page = browser.new_page(viewport={"width": shape.width, "height": shape.height})
                page.goto(f"{server.url}/runtime/stage.html?shape={name}")
                page.evaluate("async () => { window.yolin = await window.yolinReady; }")
                for scene in built["scenes"]:  # each scene as it ends, with its numbers filled in
                    page.evaluate("t => window.yolin.seek(t)", scene["end"] - 0.01)
                for scene, extra in page.evaluate(OVERFLOW, built["shapes"][name]):
                    with self.subTest(shape=name, scene=scene):
                        self.assertLessEqual(extra, 3)
            browser.close()


if __name__ == "__main__":
    unittest.main()
