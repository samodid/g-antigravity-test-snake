"""Unit tests for per-snake score calculation."""

import unittest

from snake_game import scoring


class ScoreConfigTest(unittest.TestCase):
    """Tests for ScoreConfig validation."""

    def test_invalid_values_raise(self) -> None:
        with self.assertRaises(ValueError):
            scoring.ScoreConfig(points_per_food=0)
        with self.assertRaises(ValueError):
            scoring.ScoreConfig(running_food_multiplier=0)
        with self.assertRaises(ValueError):
            scoring.ScoreConfig(length_bonus_per_segment=-1)
        with self.assertRaises(ValueError):
            scoring.ScoreConfig(streak_bonus=-1)
        with self.assertRaises(ValueError):
            scoring.ScoreConfig(streak_window_ticks=0)
        with self.assertRaises(ValueError):
            scoring.ScoreConfig(poison_penalty=-1)


class ScoringCalculationTest(unittest.TestCase):
    """Tests for base, length, and streak scoring rules."""

    def test_food_length_and_streak_accumulate(self) -> None:
        cfg = scoring.ScoreConfig(
            points_per_food=10,
            length_bonus_per_segment=2,
            streak_bonus=5,
            streak_window_ticks=3,
        )
        score = scoring.SnakeScore()

        # First food: 10 base + 0 streak + 2 length = 12.
        score = scoring.record_food_eaten(
            score,
            snake_length=4,
            initial_length=3,
            score_config=cfg,
        )
        self.assertEqual(score.food_eaten, 1)
        self.assertEqual(score.streak, 1)
        self.assertEqual(score.max_streak, 1)
        self.assertEqual(score.food_points, 10)
        self.assertEqual(score.streak_points, 0)
        self.assertEqual(score.length_bonus, 2)
        self.assertEqual(score.total, 12)

        # Second food within window: 20 base + 5 streak + 4 length = 29.
        score = scoring.record_tick_without_food(
            score,
            snake_length=4,
            initial_length=3,
            score_config=cfg,
        )
        score = scoring.record_food_eaten(
            score,
            snake_length=5,
            initial_length=3,
            score_config=cfg,
        )
        self.assertEqual(score.streak, 2)
        self.assertEqual(score.max_streak, 2)
        self.assertEqual(score.streak_points, 5)
        self.assertEqual(score.length_bonus, 4)
        self.assertEqual(score.total, 29)

        # Third food within window: 30 base + (5 + 10) streak + 6 length = 51.
        score = scoring.record_food_eaten(
            score,
            snake_length=6,
            initial_length=3,
            score_config=cfg,
        )
        self.assertEqual(score.streak, 3)
        self.assertEqual(score.streak_points, 15)
        self.assertEqual(score.total, 51)

    def test_streak_expires_without_losing_earned_points(self) -> None:
        cfg = scoring.ScoreConfig(
            points_per_food=10,
            length_bonus_per_segment=0,
            streak_bonus=5,
            streak_window_ticks=2,
        )
        score = scoring.record_food_eaten(
            scoring.SnakeScore(),
            snake_length=3,
            initial_length=3,
            score_config=cfg,
        )
        score = scoring.record_food_eaten(
            score,
            snake_length=3,
            initial_length=3,
            score_config=cfg,
        )
        self.assertEqual(score.streak, 2)
        self.assertEqual(score.total, 25)

        for _ in range(3):
            score = scoring.record_tick_without_food(
                score,
                snake_length=3,
                initial_length=3,
                score_config=cfg,
            )
        self.assertEqual(score.streak, 0)
        self.assertEqual(score.max_streak, 2)
        self.assertEqual(score.total, 25)

        # Next food restarts streak at 1 without adding streak bonus.
        score = scoring.record_food_eaten(
            score,
            snake_length=3,
            initial_length=3,
            score_config=cfg,
        )
        self.assertEqual(score.streak, 1)
        self.assertEqual(score.streak_points, 5)
        self.assertEqual(score.total, 35)

    def test_poison_reduces_score_breaks_streak_and_clamps_zero(self) -> None:
        cfg = scoring.ScoreConfig(
            points_per_food=10,
            length_bonus_per_segment=2,
            streak_bonus=5,
            streak_window_ticks=5,
            poison_penalty=10,
        )
        score = scoring.record_food_eaten(
            scoring.SnakeScore(),
            snake_length=4,
            initial_length=3,
            score_config=cfg,
        )
        self.assertEqual(score.total, 12)
        self.assertEqual(score.streak, 1)

        poisoned = scoring.record_poison_eaten(
            score,
            snake_length=3,
            initial_length=3,
            score_config=cfg,
        )
        self.assertEqual(poisoned.poison_eaten, 1)
        self.assertEqual(poisoned.poison_penalty, 10)
        self.assertEqual(poisoned.streak, 0)
        self.assertEqual(poisoned.length_bonus, 0)
        self.assertEqual(poisoned.total, 0)

    def test_running_food_awards_ten_times_base_points(self) -> None:
        cfg = scoring.ScoreConfig(
            points_per_food=10,
            running_food_multiplier=10,
            length_bonus_per_segment=2,
            streak_bonus=5,
        )
        score = scoring.record_food_eaten(
            scoring.SnakeScore(),
            snake_length=4,
            initial_length=3,
            score_config=cfg,
            is_running_food=True,
        )
        self.assertEqual(score.food_eaten, 1)
        self.assertEqual(score.running_food_eaten, 1)
        self.assertEqual(score.food_points, 100)
        self.assertEqual(score.length_bonus, 2)
        self.assertEqual(score.total, 102)

    def test_kamikaze_hit_halves_score_and_breaks_streak(self) -> None:
        cfg = scoring.ScoreConfig(
            points_per_food=10,
            running_food_multiplier=10,
            length_bonus_per_segment=2,
            streak_bonus=5,
        )
        score = scoring.record_food_eaten(
            scoring.SnakeScore(),
            snake_length=4,
            initial_length=3,
            score_config=cfg,
            is_running_food=True,
        )
        self.assertEqual(score.total, 102)
        self.assertEqual(score.streak, 1)

        hit = scoring.record_kamikaze_hit(
            score,
            snake_length=4,
            initial_length=3,
            score_config=cfg,
        )
        self.assertEqual(hit.kamikaze_hits, 1)
        self.assertEqual(hit.streak, 0)
        self.assertEqual(hit.total, 51)

    def test_leader_label(self) -> None:
        self.assertEqual(scoring.leader_label(10, 5), "You lead")
        self.assertEqual(scoring.leader_label(5, 10), "AI leads")
        self.assertEqual(scoring.leader_label(10, 10), "Tie")


if __name__ == "__main__":
    unittest.main()
