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


if __name__ == "__main__":
    unittest.main()
