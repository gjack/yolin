"""Checks on what each chart accepts."""

import unittest

from pydantic import ValidationError

from yolin.components import COMPONENTS


class ChartTest(unittest.TestCase):
    def accept(self, name, **props):
        """Return the cues available to a scene with these props."""
        component = COMPONENTS[name]
        return component.cues_for(component.props.model_validate(props))

    def refuse(self, reason, name, **props):
        with self.assertRaises(ValidationError) as caught:
            self.accept(name, **props)
        self.assertIn(reason, str(caught.exception))

    def test_number_line(self):
        marker = {"at": 30, "label": "Start"}
        self.assertEqual(self.accept("number-line", max=100, markers=[marker]), {"draw", "item-1"})
        self.refuse("between 0 and 20", "number-line", max=20, markers=[marker])
        self.refuse("less than max", "number-line", min=5, max=5, markers=[marker])
        self.refuse("lower to a higher", "number-line", max=100, markers=[marker],
                    range={"from": 60, "to": 30})

    def test_timeline(self):
        event = {"when": "May", "label": "Launch"}
        self.assertEqual(self.accept("timeline", events=[event] * 3), {"item-1", "item-2", "item-3"})
        self.refuse("at most 6", "timeline", events=[event] * 7)

    def test_bars(self):
        items = [{"label": "A", "value": 3}, {"label": "B", "value": 8}]
        self.assertEqual(self.accept("bars", items=items), {"draw", "item-1", "item-2"})
        self.refuse("larger than max", "bars", items=items, max=5)
        self.refuse("greater than or equal to 0", "bars", items=[items[0], {"label": "C", "value": -1}])

    def test_progress(self):
        self.assertEqual(self.accept("progress", items=[{"label": "A", "value": 40}]), {"fill", "item-1"})
        self.refuse("larger than max (100)", "progress", items=[{"label": "A", "value": 140}])

    def test_stacked_bars(self):
        rows = [{"label": "Spring", "values": [1, 2]}]
        self.assertEqual(self.accept("stacked-bars", parts=["A", "B"], rows=rows), {"draw", "item-1"})
        self.refuse("each of the 3 parts", "stacked-bars", parts=["A", "B", "C"], rows=rows)

    def test_compare(self):
        zero = {"label": "Now", "value": 0}
        self.assertEqual(self.accept("compare", before={"label": "Then", "value": 4}, after=zero),
                         {"before", "after", "note"})
        self.refuse("both be zero", "compare", before=zero, after=zero)

    def test_line_chart(self):
        series = [{"name": "A", "values": [-2, 5]}]
        self.assertEqual(self.accept("line-chart", labels=["x", "y"], series=series, min=-5),
                         {"draw", "note"})
        self.refuse("min must be -2 or less", "line-chart", labels=["x", "y"], series=series)
        self.refuse("each of the 3 labels", "line-chart", labels=["x", "y", "z"], series=series)

    def test_status(self):
        self.assertEqual(self.accept("status", items=[{"text": "A", "status": "done"}]), {"item-1"})
        self.refuse("'done', 'doing', 'todo' or 'blocked'", "status",
                    items=[{"text": "A", "status": "maybe"}])

    def test_checklist(self):
        self.assertEqual(self.accept("checklist", items=[{"text": "A"}, {"text": "B", "ok": False}]),
                         {"item-1", "item-2"})

    def test_diagram(self):
        boxes = [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]
        arrow = {"from": "a", "to": "b"}
        self.assertEqual(self.accept("diagram", boxes=boxes, arrows=[arrow]),
                         {"item-1", "item-2", "arrow-1"})
        self.refuse("'c', which isn't a box", "diagram", boxes=boxes, arrows=[{"from": "a", "to": "c"}])
        self.refuse("its own box", "diagram", boxes=boxes, arrows=[{"from": "a", "to": "a"}])
        self.refuse("same way", "diagram", boxes=boxes, arrows=[arrow, arrow])


if __name__ == "__main__":
    unittest.main()
