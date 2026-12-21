"""Unit tests for game configuration and orchestration."""

import io
import random
import unittest
from unittest import mock

from snake_game import config
from snake_game import game
from snake_game import main
from snake_game import models


class _FakeRenderer:
    """In-memory Renderer double for testing SnakeGame.run()."""

    def __init__(self, events: list[models.InputEvent]) -> None:
        self._events = list(events)
        self.states: list[models.GameState] = []
        self.closed = False

    def render(self, state: models.GameState) -> None:
        self.states.append(state)

    def poll_input(self) -> models.InputEvent:
        if self._events:
            return self._events.pop(0)
        return models.InputEvent()

    def close(self) -> None:
        self.closed = True


class GameConfigTest(unittest.TestCase):
    """Tests for GameConfig validation."""

    def test_invalid_board_dimensions_raise(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(board_width=3, board_height=10)

    def test_invalid_initial_length_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(board_width=6, initial_length=6)

    def test_non_positive_tick_rate_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(tick_rate_hz=0)

    def test_non_positive_food_count_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(food_count=0)


class SnakeGameTest(unittest.TestCase):
    """Tests for SnakeGame simulation and loop behavior."""

    def test_reset_places_snake_and_food_within_bounds(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=5, board_height=5, initial_length=4),
            rng=random.Random(42),
        )
        state = session.state
        self.assertEqual(state.status, models.GameStatus.READY)
        self.assertEqual(len(state.snake.body), 4)
        self.assertIsNotNone(state.ai_snake)
        assert state.ai_snake is not None
        self.assertEqual(len(state.ai_snake.body), 4)
        self.assertTrue(
            set(state.snake.body).isdisjoint(set(state.ai_snake.body))
        )
        self.assertEqual(len(state.foods), 10)
        for food in state.foods:
            self.assertNotIn(food, state.snake.body)
            self.assertNotIn(food, state.ai_snake.body)
            self.assertGreaterEqual(food.x, 0)
            self.assertLess(food.x, state.board_width)
            self.assertGreaterEqual(food.y, 0)
            self.assertLess(food.y, state.board_height)
        for segment in (*state.snake.body, *state.ai_snake.body):
            self.assertGreaterEqual(segment.x, 0)
            self.assertLess(segment.x, state.board_width)
            self.assertGreaterEqual(segment.y, 0)
            self.assertLess(segment.y, state.board_height)

    def test_set_direction_ignores_direct_reversal(self) -> None:
        session = game.SnakeGame(rng=random.Random(1))
        session.set_direction(models.Direction.LEFT)
        self.assertIsNone(session._pending_direction)

        session.set_direction(models.Direction.UP)
        self.assertEqual(session._pending_direction, models.Direction.UP)

    def test_step_moves_snake_and_starts_running(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=3,
            ),
            rng=random.Random(1),
        )
        start_head = session.state.snake.head
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(
            state.snake.head,
            start_head.moved(models.Direction.RIGHT),
        )
        self.assertEqual(len(state.snake.body), 3)

    def test_step_eating_food_grows_snake_and_increments_score(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=8, board_height=8, initial_length=3),
            rng=random.Random(0),
        )
        next_cell = session.state.snake.head.moved(models.Direction.RIGHT)
        other_foods = frozenset(
            models.Position(x=x, y=0) for x in range(8)
        ) | frozenset({models.Position(x=0, y=1)})
        starting_foods = other_foods | frozenset({next_cell})
        self.assertEqual(len(starting_foods), 10)
        session.state = models.GameState(
            board_width=8,
            board_height=8,
            snake=session.state.snake,
            foods=starting_foods,
            score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.score, 12)
        self.assertEqual(state.player_score.food_eaten, 1)
        self.assertEqual(state.player_score.food_points, 10)
        self.assertEqual(state.player_score.length_bonus, 2)
        self.assertEqual(len(state.snake.body), 4)
        self.assertEqual(state.snake.head, next_cell)
        self.assertEqual(len(state.foods), 10)
        self.assertTrue(other_foods.issubset(state.foods))
        self.assertFalse(any(food in state.snake.body for food in state.foods))

    def test_step_wall_collision_turns_and_continues(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=4, board_height=4, initial_length=2),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(
                body=(models.Position(3, 1), models.Position(2, 1)),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset({models.Position(0, 0)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.DOWN)
        self.assertEqual(state.snake.head, models.Position(3, 2))
        self.assertEqual(state.score, 0)

    def test_step_corner_wall_collision_picks_open_direction(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=4, board_height=4, initial_length=2),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(
                body=(models.Position(3, 3), models.Position(2, 3)),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset({models.Position(0, 0)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.UP)
        self.assertEqual(state.snake.head, models.Position(3, 2))

    def test_step_allows_moving_into_vacating_tail(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=5, board_height=5, initial_length=4),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=5,
            board_height=5,
            snake=models.Snake(
                body=(
                    models.Position(2, 2),
                    models.Position(3, 2),
                    models.Position(3, 3),
                    models.Position(2, 3),
                ),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(0, 0)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        session.set_direction(models.Direction.DOWN)
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.head, models.Position(2, 3))

    def test_step_self_collision_turns_and_continues(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=6, board_height=6, initial_length=5),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=6,
            board_height=6,
            snake=models.Snake(
                body=(
                    models.Position(2, 2),
                    models.Position(3, 2),
                    models.Position(3, 3),
                    models.Position(2, 3),
                    models.Position(1, 3),
                ),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(0, 0)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        session.set_direction(models.Direction.DOWN)
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.LEFT)
        self.assertEqual(state.snake.head, models.Position(1, 2))

    def test_step_trapped_snake_swaps_head_and_tail_and_continues(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=5, board_height=5, initial_length=3),
            rng=random.Random(0),
        )
        body = (
            models.Position(0, 0),
            models.Position(1, 0),
            models.Position(2, 0),
            models.Position(2, 1),
            models.Position(1, 1),
            models.Position(0, 1),
            models.Position(0, 2),
            models.Position(1, 2),
            models.Position(2, 2),
        )
        session.state = models.GameState(
            board_width=5,
            board_height=5,
            snake=models.Snake(body=body, direction=models.Direction.LEFT),
            foods=frozenset({models.Position(4, 4)}),
            score=1,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.RIGHT)
        self.assertEqual(state.snake.head, models.Position(3, 2))
        self.assertEqual(state.snake.body[-1], models.Position(1, 0))
        self.assertEqual(len(state.snake.body), len(body))

    def test_step_swapped_tail_at_wall_auto_turns(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=5, board_height=5, initial_length=3),
            rng=random.Random(0),
        )
        body = (
            models.Position(0, 0),
            models.Position(1, 0),
            models.Position(2, 0),
            models.Position(2, 1),
            models.Position(1, 1),
            models.Position(0, 1),
            models.Position(0, 2),
            models.Position(1, 2),
            models.Position(2, 2),
            models.Position(3, 2),
            models.Position(4, 2),
        )
        session.state = models.GameState(
            board_width=5,
            board_height=5,
            snake=models.Snake(body=body, direction=models.Direction.UP),
            foods=frozenset({models.Position(4, 4)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.DOWN)
        self.assertEqual(state.snake.head, models.Position(4, 3))
        self.assertEqual(len(state.snake.body), len(body))

    def test_step_both_ends_trapped_swaps_and_stays_alive(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=4, board_height=4, initial_length=3),
            rng=random.Random(0),
        )
        body = (
            models.Position(0, 0),
            models.Position(1, 0),
            models.Position(2, 0),
            models.Position(3, 0),
            models.Position(3, 1),
            models.Position(2, 1),
            models.Position(1, 1),
            models.Position(0, 1),
            models.Position(0, 2),
            models.Position(0, 3),
            models.Position(1, 3),
            models.Position(1, 2),
            models.Position(2, 2),
            models.Position(3, 2),
            models.Position(3, 3),
            models.Position(2, 3),
        )
        session.state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(body=body, direction=models.Direction.LEFT),
            foods=frozenset(),
            score=10,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.head, models.Position(2, 3))
        self.assertEqual(state.snake.direction, models.Direction.LEFT)
        self.assertEqual(state.snake.body, tuple(reversed(body)))

    def test_immortal_turn_can_eat_food(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=4,
                board_height=4,
                initial_length=2,
                food_count=1,
            ),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(
                body=(models.Position(3, 1), models.Position(2, 1)),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset({models.Position(3, 2)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.DOWN)
        self.assertEqual(state.snake.head, models.Position(3, 2))
        self.assertEqual(state.score, 12)
        self.assertEqual(state.player_score.food_eaten, 1)
        self.assertEqual(len(state.snake.body), 3)
        self.assertEqual(len(state.foods), 1)

    def test_filling_board_sets_won(self) -> None:
        body = tuple(
            models.Position(x=x, y=y)
            for y in range(4)
            for x in range(4)
            if not (x == 3 and y == 3)
        )
        session = game.SnakeGame(
            config.GameConfig(board_width=4, board_height=4, initial_length=2),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(
                body=tuple(reversed(body)),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset({models.Position(x=3, y=3)}),
            score=10,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.WON)
        self.assertEqual(state.foods, frozenset())
        self.assertEqual(state.player_score.food_eaten, 1)
        self.assertEqual(state.score, 38)

    def test_toggle_pause_freezes_step(self) -> None:
        session = game.SnakeGame(rng=random.Random(0))
        running = session.step()
        self.assertEqual(running.status, models.GameStatus.RUNNING)

        session.toggle_pause()
        self.assertEqual(session.state.status, models.GameStatus.PAUSED)
        frozen = session.step()
        self.assertEqual(frozen, session.state)

        session.toggle_pause()
        self.assertEqual(session.state.status, models.GameStatus.RUNNING)

    def test_run_handles_events_and_closes_renderer(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                tick_rate_hz=1000.0,
            ),
            rng=random.Random(0),
        )
        fake_ui = _FakeRenderer(
            events=[
                models.InputEvent(direction=models.Direction.UP),
                models.InputEvent(pause_toggled=True),
                models.InputEvent(restart_requested=True),
                models.InputEvent(quit_requested=True),
            ]
        )
        session.run(fake_ui, max_ticks=10)
        self.assertTrue(fake_ui.closed)
        self.assertGreaterEqual(len(fake_ui.states), 4)

    def test_ai_snake_hunts_food_and_scores(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=8,
                board_height=8,
                initial_length=2,
                food_count=1,
            ),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=8,
            board_height=8,
            snake=models.Snake(
                body=(models.Position(0, 0), models.Position(0, 1)),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(4, 4), models.Position(5, 4)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(4, 6)}),
            score=0,
            ai_score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        assert state.ai_snake is not None
        self.assertEqual(state.ai_snake.head, models.Position(4, 5))
        state = session.step()
        assert state.ai_snake is not None
        self.assertEqual(state.ai_snake.head, models.Position(4, 6))
        self.assertEqual(state.ai_score, 12)
        self.assertEqual(state.ai_score_details.food_eaten, 1)
        self.assertEqual(state.ai_score_details.food_points, 10)
        self.assertEqual(state.ai_score_details.length_bonus, 2)
        self.assertEqual(len(state.ai_snake.body), 3)
        self.assertEqual(len(state.foods), 1)

    def test_ai_snake_routes_around_player_snake(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=8,
                board_height=8,
                initial_length=3,
                food_count=1,
            ),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=8,
            board_height=8,
            snake=models.Snake(
                body=(
                    models.Position(3, 4),
                    models.Position(3, 3),
                    models.Position(3, 2),
                ),
                direction=models.Direction.UP,
            ),
            ai_snake=models.Snake(
                body=(models.Position(4, 4), models.Position(5, 4)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(2, 4)}),
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        assert state.ai_snake is not None
        self.assertTrue(
            set(state.snake.body).isdisjoint(set(state.ai_snake.body))
        )
        self.assertNotEqual(state.ai_snake.head, models.Position(3, 4))

    def test_ai_snake_swaps_head_and_tail_when_trapped(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=5,
                board_height=5,
                initial_length=3,
                food_count=1,
            ),
            rng=random.Random(0),
        )
        ai_body = (
            models.Position(0, 0),
            models.Position(1, 0),
            models.Position(2, 0),
            models.Position(2, 1),
            models.Position(1, 1),
            models.Position(0, 1),
            models.Position(0, 2),
            models.Position(1, 2),
            models.Position(2, 2),
        )
        session.state = models.GameState(
            board_width=5,
            board_height=5,
            snake=models.Snake(
                body=(models.Position(4, 0), models.Position(4, 1)),
                direction=models.Direction.DOWN,
            ),
            ai_snake=models.Snake(
                body=ai_body,
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(4, 4)}),
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        assert state.ai_snake is not None
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.ai_snake.head, models.Position(3, 2))
        self.assertEqual(state.ai_snake.direction, models.Direction.RIGHT)
        self.assertEqual(len(state.ai_snake.body), len(ai_body))

    def test_cli_ascii_preview_returns_zero(self) -> None:
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            code = main.main(
                [
                    "--width",
                    "8",
                    "--height",
                    "6",
                    "--seed",
                    "7",
                    "--ascii-preview",
                ]
            )
        self.assertEqual(code, 0)
        output = buf.getvalue()
        self.assertIn("+", output)
        self.assertIn("*", output)
        self.assertIn(">", output)

    def test_cli_invalid_config_returns_two(self) -> None:
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            code = main.main(["--width", "2"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
