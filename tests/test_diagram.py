"""Checks on how diagrams are laid out."""

import re
import unittest

from yolin import diagram, shapes


def boxes(*names):
    return [{"id": name, "label": name, "note": None, "color": None} for name in names]


def arrow(start, end, label=None, both=False):
    return {"from": start, "to": end, "label": label, "both": both}


SHAPES = {
    "chain": (boxes(*"abcde"), [arrow(*pair) for pair in ("ab", "bc", "cd", "de")]),
    "skips a layer": (boxes(*"abcd"), [arrow(*pair) for pair in ("ab", "bc", "cd", "ad", "ac")]),
    "goes back": (boxes(*"abcd"), [arrow(*pair) for pair in ("ab", "bc", "bd", "ca", "db")]),
    "there and back": (boxes(*"abc"), [arrow("a", "b", "ask"), arrow("b", "a", "answer"),
                                       arrow("a", "c", both=True)]),
    "skips past a crowd": (boxes(*"abcdef"), [arrow(*pair) for pair in ("ab", "ac", "ad", "be", "ce", "de",
                                                                       "ef", "cf", "af")]),
    "separate": (boxes(*"abcd"), [arrow("a", "b"), arrow("c", "d")]),
}


def corners(path):
    """Points along a path. Curves are followed closely enough to see what they cross."""
    points, here = [], None
    for command, numbers in re.findall(r"([MLCQ])([^MLCQ]*)", path):
        values = [float(n) for n in numbers.split()]
        spots = list(zip(values[::2], values[1::2]))
        if command in "ML":
            curve = [here or spots[0], spots[0]]
        else:
            curve = [here, *spots]
        for step in range(41):
            level, t = curve, step / 40
            while len(level) > 1:
                level = [tuple(p + (q - p) * t for p, q in zip(a, b)) for a, b in zip(level, level[1:])]
            points.append(level[0])
        here = spots[-1]
    return points


class DiagramTest(unittest.TestCase):
    def each(self):
        for name, (items, arrows) in SHAPES.items():
            for way in ("right", "down"):
                yield f"{name}, {way}", diagram.layout(items, arrows, way)

    def test_arrows_never_cross_a_box(self):
        for name, placed in self.each():
            with self.subTest(name):
                for line in placed["arrows"]:
                    for x, y in corners(line["path"]):
                        for box in placed["boxes"]:
                            inside = (box["x"] + 1 < x < box["x"] + box["width"] - 1
                                      and box["y"] + 1 < y < box["y"] + box["height"] - 1)
                            self.assertFalse(inside, f"{line['from']}{line['to']} crosses {box['id']}")

    def test_everything_fits(self):
        for name, placed in self.each():
            with self.subTest(name):
                dx, dy = placed["shift"]
                points = [p for line in placed["arrows"] for p in corners(line["path"])]
                for box in placed["boxes"]:
                    points += [(box["x"], box["y"]), (box["x"] + box["width"], box["y"] + box["height"])]
                for x, y in points:
                    self.assertTrue(-1 <= x + dx <= diagram.ROOM[0] + 1, x + dx)
                    self.assertTrue(-1 <= y + dy <= placed["height"] + 1, y + dy)
                self.assertLessEqual(placed["height"], diagram.ROOM[1] + 1)

    def test_boxes_do_not_overlap(self):
        for name, placed in self.each():
            with self.subTest(name):
                for n, a in enumerate(placed["boxes"]):
                    for b in placed["boxes"][n + 1:]:
                        apart = (abs(a["x"] - b["x"]) >= a["width"] + 20
                                 or abs(a["y"] - b["y"]) >= a["height"] + 20)
                        self.assertTrue(apart, f"{a['id']} and {b['id']}")

    def test_a_skipping_arrow_does_not_push_boxes_aside(self):
        items, arrows = boxes(*"abcd"), [arrow(*pair) for pair in ("ab", "bc", "cd", "bd")]
        placed = diagram.layout(items, arrows, "down")
        self.assertEqual(len({box["x"] for box in placed["boxes"]}), 1)
        *_, last, around = placed["arrows"]
        self.assertNotEqual(last["tips"], around["tips"])  # they arrive on different sides

    def test_every_shape_gets_a_layout_that_fits(self):
        chain = [f"Step {n}" for n in range(6)]
        cases = [*SHAPES.values(), (boxes(*chain), [arrow(*pair, "then") for pair in zip(chain, chain[1:])])]
        for items, arrows in cases:
            for name, placed in diagram.layouts(items, arrows, "right").items():
                with self.subTest(name):
                    width, height = shapes.SHAPES[name].room
                    self.assertLessEqual(placed["width"] * placed["zoom"], width + 1)
                    self.assertLessEqual(placed["height"] * placed["zoom"], height - 139)

    def test_too_much_is_explained(self):
        items = boxes(*(f"unreasonably-long-name-{n}" for n in range(12)))
        arrows = [arrow(a["id"], b["id"]) for a, b in zip(items, items[1:])]
        with self.assertRaisesRegex(ValueError, "doesn't fit"):
            diagram.layout(items, arrows)


if __name__ == "__main__":
    unittest.main()
