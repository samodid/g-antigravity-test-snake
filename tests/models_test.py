"""Unit tests for domain models."""

import unittest

from snake_game import models


class DirectionTest(unittest.TestCase):
    """Tests for Direction helpers."""

    def test_is_opposite_true_for_opposing_pairs(self) -> None:
        self.assertTrue(models.Direction.UP.is_opposite(models.Direction.DOWN))
        self.assertTrue(
            models.Direction.LEFT.is_opposite(models.Direction.RIGHT)
        )

    def test_is_opposite_false_for_perpendicular_and_same(self) -> None:
        self.assertFalse(models.Direction.UP.is_opposite(models.Direction.LEFT))
        self.assertFalse(models.Direction.UP.is_opposite(models.Direction.UP))


class PositionTest(unittest.TestCase):
    """Tests for Position movement."""

    def test_moved_applies_direction_delta(self) -> None:
        start = models.Position(x=5, y=5)
        self.assertEqual(
            start.moved(models.Direction.RIGHT),
            models.Position(x=6, y=5),
        )
        self.assertEqual(
            start.moved(models.Direction.UP),
            models.Position(x=5, y=4),
        )


if __name__ == "__main__":
    unittest.main()
